import { AppLogoComponent } from '../ui/app-logo/app-logo';

/**
 * The app logo as a standalone SVG document (e.g. a favicon), in the given
 * gradient colours. Same geometry as `public/icons/icon.svg`: the logo's
 * 32-unit paths drawn at 62 % of a 512 tile.
 */
export function appLogoSvg(from: string, to: string): string {
  const checks = AppLogoComponent.ROWS.map((row) => row.check).join(' ');
  const lines = AppLogoComponent.ROWS.map((row) => row.line).join(' ');
  return (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">' +
    '<defs><linearGradient id="bg" x1="0.25" y1="0" x2="0.75" y2="1">' +
    `<stop offset="0" stop-color="${from}"/><stop offset="1" stop-color="${to}"/>` +
    '</linearGradient></defs>' +
    '<rect width="512" height="512" rx="112" fill="url(#bg)"/>' +
    '<g transform="translate(97.28 97.28) scale(9.92)" fill="none" stroke="#fff"' +
    ' stroke-width="3" stroke-linecap="round" stroke-linejoin="round">' +
    `<path d="${checks}"/><path d="${lines}" stroke-opacity="0.7"/>` +
    '</g></svg>'
  );
}
