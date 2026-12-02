// Set by `ng serve --define` in the dev stack (docker-compose.override.yml).
declare const PRIMEUI_LICENSE: string | undefined;

export const environment = {
  production: false,
  apiUrl: 'http://localhost:8000',
  // Registers the Angular service worker (PWA). Off for `ng serve`: a
  // service worker in development keeps serving stale code.
  serviceWorker: false,
  // PrimeNG 22 license key (https://primeui.dev/licenses). Empty = PrimeNG shows
  // an "Invalid PrimeUI License" banner. `make dev` takes it from PRIMEUI_LICENSE
  // in docker/docker.env; never commit a key here.
  primeUiLicense: typeof PRIMEUI_LICENSE === 'string' ? PRIMEUI_LICENSE : '',
};
