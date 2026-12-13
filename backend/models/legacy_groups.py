"""
LEGACY-GROUPS: categories were called "groups" one release ago.

A frontend from that release keeps running until the page is reloaded (service
worker) and may still hold changes queued offline, so requests with the old
names are accepted and responses carry both. None of it is part of the OpenAPI
schema. Delete this module and everything marked LEGACY-GROUPS one release after
the rename.
"""

from typing import Any

from pydantic import AliasChoices, BaseModel, model_serializer

# Response keys, by alias (what the API sends) and by field name.
_RENAMED_KEYS = (
    ("categoryId", "groupId"),
    ("category_id", "group_id"),
    ("category", "group"),
    ("newCategory", "newGroup"),
    ("new_category", "new_group"),
)


def accepts(alias: str, name: str, legacy: str) -> AliasChoices:
    """Validation aliases of a request field that still accepts its old name."""
    # The first choice is the one the OpenAPI schema shows.
    return AliasChoices(alias, name, legacy)


class AlsoSendsGroupKeys(BaseModel):
    """Response mixin: repeats category values under the old "group" keys."""

    # No return annotation: that would replace the schema in OpenAPI.
    @model_serializer(mode="wrap")
    def _add_group_keys(self, handler):
        data: dict[str, Any] = handler(self)
        for new, old in _RENAMED_KEYS:
            if new in data:
                data[old] = data[new]
        return data
