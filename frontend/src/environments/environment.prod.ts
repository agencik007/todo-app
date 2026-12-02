export const environment = {
  production: true,
  apiUrl: 'http://localhost:8000',
  // Registers the Angular service worker (PWA). Off for `ng serve`: a
  // service worker in development keeps serving stale code.
  serviceWorker: true,
  // PrimeNG 22 license key (https://primeui.dev/licenses). Empty = PrimeNG shows
  // an "Invalid PrimeUI License" banner. The production build bakes it in from
  // the PRIMEUI_LICENSE build arg; never commit a key here.
  primeUiLicense: '',
};
