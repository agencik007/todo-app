import { Routes } from '@angular/router';
import { authGuard } from './core/guards/auth.guard';
import { guestGuard } from './core/guards/guest.guard';
import { onboardingGuard, welcomeGuard } from './core/guards/onboarding.guard';

export const routes: Routes = [
  {
    path: '',
    redirectTo: '/todos',
    pathMatch: 'full',
  },
  {
    path: 'login',
    loadComponent: () => import('./features/auth/components/login/login').then((m) => m.LoginComponent),
    canActivate: [guestGuard],
  },
  {
    path: 'register',
    loadComponent: () => import('./features/auth/components/register/register').then((m) => m.RegisterComponent),
    canActivate: [guestGuard],
  },
  {
    path: 'check-email',
    loadComponent: () =>
      import('./features/auth/components/check-email/check-email').then((m) => m.CheckEmailComponent),
  },
  {
    path: 'forgot-password',
    loadComponent: () =>
      import('./features/auth/components/forgot-password/forgot-password').then((m) => m.ForgotPasswordComponent),
    canActivate: [guestGuard],
  },
  {
    path: 'reset-password',
    loadComponent: () =>
      import('./features/auth/components/reset-password/reset-password').then((m) => m.ResetPasswordComponent),
    canActivate: [guestGuard],
  },
  {
    // No guestGuard: a signed-in user opens it from Settings to set a password.
    path: 'reset-password/:token',
    loadComponent: () =>
      import('./features/auth/components/reset-password/reset-password').then((m) => m.ResetPasswordComponent),
  },
  {
    // No guard either: the link works signed in or out.
    path: 'delete-account/:token',
    loadComponent: () =>
      import('./features/auth/components/delete-account-confirm/delete-account-confirm').then(
        (m) => m.DeleteAccountConfirmComponent,
      ),
  },
  {
    path: 'verify-email',
    loadComponent: () =>
      import('./features/auth/components/verify-email/verify-email').then((m) => m.VerifyEmailComponent),
  },
  {
    path: 'verify-email/:token',
    loadComponent: () =>
      import('./features/auth/components/verify-email/verify-email').then((m) => m.VerifyEmailComponent),
  },
  {
    path: 'privacy',
    loadComponent: () =>
      import('./features/legal/components/privacy-policy/privacy-policy').then((m) => m.PrivacyPolicyComponent),
  },
  {
    path: 'todos',
    loadComponent: () => import('./features/todos/components/todo-list/todo-list').then((m) => m.TodoListComponent),
    canActivate: [authGuard, onboardingGuard],
  },
  {
    path: 'welcome',
    loadComponent: () => import('./features/onboarding/components/welcome/welcome').then((m) => m.WelcomeComponent),
    canActivate: [authGuard, welcomeGuard],
  },
  {
    path: '**',
    redirectTo: '/todos',
  },
];
