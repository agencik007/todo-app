import { RenderMode, ServerRoute } from '@angular/ssr';

export const serverRoutes: ServerRoute[] = [
  {
    path: 'reset-password/:token',
    renderMode: RenderMode.Server,
  },
  {
    path: 'delete-account/:token',
    renderMode: RenderMode.Server,
  },
  {
    path: 'verify-email/:token',
    renderMode: RenderMode.Server,
  },
  {
    path: '**',
    renderMode: RenderMode.Prerender,
  },
];
