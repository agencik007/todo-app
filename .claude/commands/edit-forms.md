# edit-forms

Globally edit all user forms in the project according to the Angular Style Guide and Signal Forms API (stable since Angular 22).

---

## Forms in the project

| Name | HTML | TS/Component |
|------|------|--------------|
| Login | `frontend/src/app/features/auth/components/login/login.html` | `login/login.ts` |
| Register | `frontend/src/app/features/auth/components/register/register.html` | `register/register.ts` |
| Forgot Password | `frontend/src/app/features/auth/components/forgot-password/forgot-password.html` | `forgot-password/forgot-password.ts` |
| Reset Password | `frontend/src/app/features/auth/components/reset-password/reset-password.html` | `reset-password/reset-password.ts` |
| Todo Form | `frontend/src/app/features/todos/components/todo-form/todo-form.html` | `todo-form/todo-form.ts` |
| Category Form | `frontend/src/app/features/categories/components/category-form/category-form.html` | `category-form/category-form.component.ts` |
| Delete Account | `frontend/src/app/layout/auth-nav/components/delete-account-dialog/delete-account-dialog.html` | `delete-account-dialog/delete-account-dialog.ts` |
| API Token Form | `frontend/src/app/layout/auth-nav/components/api-tokens/api-tokens.html` | `api-tokens/api-tokens.ts` |

---

## Angular Style Guide — applicable rules

### File naming and structure
- Name files with dashes and keep the existing file names (`login.ts`, `category-form.component.ts`)
- Organize files by feature, not by type (no `/components` at root)
- Component selectors with application prefix (e.g. `app-login`, `app-todo-form`)

### Component structure (TypeScript)
- Use `inject()` instead of constructor injection
- Order class members as in `frontend/AGENTS.md` ("Class structure and order"); use `input()` / `output()`, not `@Input` / `@Output`
- Use `protected` for properties only accessible in the template
- Use `readonly` for values initialized by Angular
- Implement lifecycle hook interfaces (`OnInit`, `OnDestroy`) for type safety

### HTML templates
- **Do not use** `NgClass` or `NgStyle` — use native `[class.name]` and `[style.prop]` instead
- Event handler names should be descriptive: `onSubmit()`, `onEmailChange()`, not `handleClick()`
- Avoid logic in templates — delegate to `computed` signals
- Use `@if`, `@for`, `@switch` (new syntax) instead of `*ngIf`, `*ngFor`

---

## Signal Forms API (stable since Angular 22)

The examples follow `features/auth/components/login/`; when in doubt, copy that form.

### Imports
```typescript
import { form, schema, FormField } from '@angular/forms/signals';
import { required, email, minLength, maxLength, min, max, pattern } from '@angular/forms/signals';
import { validate, validateAsync, validateTree } from '@angular/forms/signals';
import { disabled, hidden, readonly, debounce } from '@angular/forms/signals';
import { apply, applyEach, applyWhen, applyWhenValue } from '@angular/forms/signals';
```

### Schema and form
Rules are function calls on the paths of the model, not arrays of validators:

```typescript
interface LoginData {
  email: string;
  password: string;
}

const loginSchema = schema<LoginData>((p) => {
  required(p.email);
  email(p.email);
  required(p.password);
  minLength(p.password, 8);
});

// In the component: a signal with the values and a form bound to it
readonly loginData = signal<LoginData>({ email: '', password: '' });
readonly loginForm = form(this.loginData, loginSchema);
```

### HTML template
The component imports `FormField` (the `[formField]` directive) and `FormsModule` (for `ngSubmit`).

```html
<form (ngSubmit)="onSubmit()">
  <input id="email" type="email" [formField]="loginForm.email" />
  @if (loginForm.email().invalid() && loginForm.email().touched()) {
    @if (loginForm.email().errors()[0]?.kind === 'required') {
      <span>{{ 'AUTH.LOGIN.ERRORS.EMAIL_REQUIRED' | translate }}</span>
    }
  }
  <button type="submit" [disabled]="loginForm().invalid()">…</button>
</form>
```

- Wrap each control in `app-form-field` (label, icon, `required` asterisk); error texts come from the i18n files.
- `p-password` takes `[formField]="$any(loginForm.password)"` (the cast works around a type clash); keep it.
- `p-select` and the other PrimeNG inputs with that clash use `[ngModel]` instead, see "Forms" in `frontend/AGENTS.md`.

### Field state
Call the field first, then read the signal: `loginForm.email().invalid()`; the whole form is `loginForm()`.

- `valid()` / `invalid()`, `touched()`, `dirty()`, `disabled()`
- `pending()` — async validation in progress
- `errors()` — array of errors, each with a `kind` (`'required'`, `'email'`, `'minLength'`, …)
- `value()` / `value.set(val)` — read and write the value

### Differences vs ReactiveFormsModule
| Reactive Forms | Signal Forms |
|---|---|
| `formControl`, `formControlName` | single `[formField]` directive |
| RxJS Observables | Angular Signals |
| `.get('field')` + casting | fully type-safe dot notation |
| `ControlValueAccessor` | simple `FormValueControl<T>` interface |
| `updateValueAndValidity()` | automatic dependency tracking |

### Gradual migration
```typescript
import { compatForm } from '@angular/forms/signals/compat';
// Bridges Signal Form with existing Reactive Forms
```

---

## Task

The user provided: **$ARGUMENTS**

### Steps:
1. Read all 8 HTML files and their corresponding TS counterparts
2. Check the currently used form system (ReactiveFormsModule / Signal Forms)
3. Identify forms that need changes (default: all)
4. Apply consistent changes across all selected forms, following:
   - Angular Style Guide (see above)
   - Signal Forms API if the task requires it
5. After editing, summarize: what you changed and in which files

If `$ARGUMENTS` is empty — list the current structure of all 8 forms:
fields, validators, CSS classes, form system in use (Reactive / Signal).
