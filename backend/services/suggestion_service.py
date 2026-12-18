"""
Category suggestion for a new todo, from local text embeddings.

For the new todo's vector q and each of the user's categories g:
name_sim = cos(q, g), knn_sim = the sum of the top-3 cos(q, t) over g's
todos divided by 3 (missing neighbours count as 0), and
score(g) = max(name_sim, knn_sim - KNN_MARGIN). The best category is "high" at
T_HIGH and "medium" at T_MED; below that, the best catalogue category the user
doesn't have is proposed at T_CATALOG; otherwise there is no suggestion.

Refinements, measured with scripts/eval_suggestions.py (on the cold-start
cases raw cosines scored 17/41; with the first two, 35/41):
- Every cosine is taken after removing the mean vector of the catalogue
  words. Short texts share a large common component in this model, so raw
  cosines rank e.g. "Coś" closest to "Zakupy" (0.67).
- A category named like a catalogue entry (either language) is also compared
  with that entry's names and keywords: name_sim is the better of the two.
- Todo-to-todo cosines run higher than todo-to-name ones (unrelated todos
  reach 0.3-0.5 after centring), so knn_sim is padded to KNN_K neighbours
  and lowered by KNN_MARGIN before it competes with name_sim. A category with
  one or two todos can't win on a single noisy cosine.
"""

import logging
import weakref
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
from sqlalchemy import update
from sqlalchemy.orm import Session

from config.category_catalog import CATEGORY_CATALOG, CatalogEntry
from models.category import Category
from models.schemas import CategorySuggestion, SuggestedNewCategory
from models.todo import Todo
from models.user import User
from services.embedder import (
    Embedder,
    bytes_to_vector,
    todo_embedding_text,
    vector_to_bytes,
)

logger = logging.getLogger(__name__)

# Tuned with scripts/eval_suggestions.py: high 44/46 precise, accuracy 77/90.
T_HIGH = 0.30
T_MED = 0.25
T_CATALOG = 0.25

KNN_K = 3
# Subtracted from knn_sim; tuned with scripts/eval_suggestions.py.
KNN_MARGIN = 0.25
BACKFILL_TODO_LIMIT = 200
# Upper bound on the past todos compared per request (newest first).
KNN_TODO_LIMIT = 1000

NO_SUGGESTION = CategorySuggestion(confidence="low")


class SuggestionsUnavailableError(Exception):
    """The embedder failed, so no suggestion can be computed."""


@dataclass(frozen=True)
class CategoryMatch:
    category_id: int
    score: float
    reason: str | None


def _embed(embedder: Embedder, texts: list[str]) -> np.ndarray:
    try:
        return embedder.embed(texts)
    except Exception as exc:
        # Logged without the texts, which are user content.
        logger.exception("Could not compute embeddings for a suggestion")
        raise SuggestionsUnavailableError from exc


def _normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


@dataclass(frozen=True)
class CatalogSpace:
    """The mean vector removed before every cosine, plus the catalogue vectors."""

    mean: np.ndarray
    # Centred match_text() vector per CATEGORY_CATALOG entry, in catalogue order.
    entries: np.ndarray

    def center(self, vectors: np.ndarray) -> np.ndarray:
        """Remove the mean and renormalize (one vector or a matrix of rows)."""
        return _normalize(vectors - self.mean)


# One space per embedder instance, so vectors of different models (or of the
# test fake) never mix. Weak keys drop the entry together with the embedder.
_spaces: "weakref.WeakKeyDictionary[Embedder, CatalogSpace]" = (
    weakref.WeakKeyDictionary()
)


def catalog_space(embedder: Embedder) -> CatalogSpace:
    """Embed the catalogue once per embedder: entries and the word mean."""
    space = _spaces.get(embedder)
    if space is None:
        words = sorted(
            {
                word
                for entry in CATEGORY_CATALOG
                for word in (
                    entry.name_pl,
                    entry.name_en,
                    *entry.keywords_pl,
                    *entry.keywords_en,
                )
            }
        )
        vectors = _embed(
            embedder, [entry.match_text() for entry in CATEGORY_CATALOG] + words
        )
        mean = vectors[len(CATEGORY_CATALOG) :].mean(axis=0)
        space = CatalogSpace(
            mean=mean, entries=_normalize(vectors[: len(CATEGORY_CATALOG)] - mean)
        )
        _spaces[embedder] = space
    return space


def _catalog_index(name: str) -> int | None:
    """Index of the catalogue entry named `name` in either language, if any."""
    folded = name.casefold()
    for index, entry in enumerate(CATEGORY_CATALOG):
        if folded in (entry.name_pl.casefold(), entry.name_en.casefold()):
            return index
    return None


def category_vectors(space: CatalogSpace, name: str, vector: np.ndarray) -> np.ndarray:
    """
    Centred vectors a category's name is compared by: the stored name vector and,
    for a category named like a catalogue entry, that entry's vector.
    """
    rows = [space.center(vector)]
    index = _catalog_index(name)
    if index is not None:
        rows.append(space.entries[index])
    return np.stack(rows)


def best_category(
    q: np.ndarray,
    categories: Sequence[tuple[int, np.ndarray]],
    todos: Sequence[tuple[int, str, np.ndarray]],
) -> CategoryMatch | None:
    """
    Score the user's categories against the query vector and return the best one.

    Args:
        q: Centred query vector.
        categories: (category_id, centred name vectors as rows; see category_vectors).
        todos: (category_id, title, centred vector) of the user's grouped todos.

    Returns:
        CategoryMatch | None: The best category with its score and reason, or None
        when there are no categories.
    """
    todo_sims: dict[int, list[tuple[float, str]]] = {}
    if todos:
        sims = np.stack([vector for _, _, vector in todos]) @ q
        for (category_id, title, _), sim in zip(todos, sims, strict=True):
            todo_sims.setdefault(category_id, []).append((float(sim), title))

    best: CategoryMatch | None = None
    for category_id, vectors in categories:
        name_sim = float((vectors @ q).max())
        top = sorted(todo_sims.get(category_id, []), key=lambda s: s[0], reverse=True)
        top = top[:KNN_K]
        knn_score = sum(sim for sim, _ in top) / KNN_K - KNN_MARGIN if top else None
        if knn_score is not None and knn_score > name_sim:
            match = CategoryMatch(category_id, knn_score, top[0][1])
        else:
            match = CategoryMatch(category_id, name_sim, None)
        if best is None or match.score > best.score:
            best = match
    return best


def best_catalog_entry(
    q: np.ndarray, space: CatalogSpace, owned_names: Iterable[str]
) -> tuple[CatalogEntry, float] | None:
    """
    Return the catalogue entry closest to the centred q among those the user
    doesn't have: none of their category names equals, casefolded, its Polish or
    English name.
    """
    owned = {name.casefold() for name in owned_names}
    sims = space.entries @ q
    best: tuple[CatalogEntry, float] | None = None
    for entry, sim in zip(CATEGORY_CATALOG, sims, strict=True):
        if entry.name_pl.casefold() in owned or entry.name_en.casefold() in owned:
            continue
        if best is None or sim > best[1]:
            best = (entry, float(sim))
    return best


def backfill_embeddings(db: Session, user: User, embedder: Embedder) -> None:
    """
    Embed the user's categories and up to BACKFILL_TODO_LIMIT newest todos that
    have no vector yet (created while the model was unavailable), in one call.

    Writes with Core updates that keep updated_at: a backfill is not an edit.

    Raises:
        SuggestionsUnavailableError: If the embedder fails.
    """
    categories = (
        db.query(Category.id, Category.name)
        .filter(Category.user_id == user.id, Category.embedding.is_(None))
        .all()
    )
    todos = (
        db.query(Todo.id, Todo.title, Todo.description)
        .filter(Todo.user_id == user.id, Todo.embedding.is_(None))
        .order_by(Todo.created_at.desc(), Todo.id.desc())
        .limit(BACKFILL_TODO_LIMIT)
        .all()
    )
    if not categories and not todos:
        return

    texts = [g.name for g in categories] + [
        todo_embedding_text(t.title, t.description) for t in todos
    ]
    vectors = iter(_embed(embedder, texts))
    for g in categories:
        db.execute(
            update(Category)
            .where(
                Category.id == g.id,
                Category.embedding.is_(None),
                Category.name == g.name,
            )
            .values(
                embedding=vector_to_bytes(next(vectors)), updated_at=Category.updated_at
            )
        )
    for t in todos:
        db.execute(
            update(Todo)
            .where(
                Todo.id == t.id,
                Todo.embedding.is_(None),
                Todo.title == t.title,
                Todo.description == t.description,
            )
            .values(
                embedding=vector_to_bytes(next(vectors)), updated_at=Todo.updated_at
            )
        )
    db.commit()


def suggest_category(
    db: Session,
    user: User,
    embedder: Embedder,
    title: str,
    description: str | None,
) -> CategorySuggestion:
    """
    Suggest one of the user's categories, or a catalogue category, for a new todo.

    Raises:
        SuggestionsUnavailableError: If the embedder fails.
    """
    backfill_embeddings(db, user, embedder)
    space = catalog_space(embedder)
    q = space.center(_embed(embedder, [todo_embedding_text(title, description)])[0])

    categories = (
        db.query(Category.id, Category.name, Category.embedding)
        .filter(Category.user_id == user.id)
        .all()
    )
    todos = (
        db.query(Todo.category_id, Todo.title, Todo.embedding)
        .filter(
            Todo.user_id == user.id,
            Todo.category_id.is_not(None),
            Todo.embedding.is_not(None),
        )
        .order_by(Todo.created_at.desc(), Todo.id.desc())
        .limit(KNN_TODO_LIMIT)
        .all()
    )

    match = best_category(
        q,
        [
            (g.id, category_vectors(space, g.name, bytes_to_vector(g.embedding)))
            for g in categories
            if g.embedding
        ],
        [
            (t.category_id, t.title, space.center(bytes_to_vector(t.embedding)))
            for t in todos
        ],
    )
    if match is not None and match.score >= T_HIGH:
        return CategorySuggestion(
            category_id=match.category_id, confidence="high", reason=match.reason
        )
    if match is not None and match.score >= T_MED:
        return CategorySuggestion(
            category_id=match.category_id, confidence="medium", reason=match.reason
        )

    catalog = best_catalog_entry(q, space, [g.name for g in categories])
    if catalog is not None and catalog[1] >= T_CATALOG:
        entry = catalog[0]
        return CategorySuggestion(
            new_category=SuggestedNewCategory(
                key=entry.key, name=entry.name(user.language), color=entry.color
            ),
            confidence="medium",
        )
    return NO_SUGGESTION
