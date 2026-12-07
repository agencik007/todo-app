/**
 * Cached `Intl` formatters: constructing one is far slower than formatting
 * with it, and lists format the same few shapes over and over. Pass only
 * options from a small fixed set - every distinct combination is kept.
 */
function cached<O extends object, F>(
  create: (lang: string, options: O) => F,
): (lang: string, options: O) => F {
  const cache = new Map<string, F>();
  return (lang, options) => {
    const key = `${lang}|${JSON.stringify(options)}`;
    let formatter = cache.get(key);
    if (!formatter) {
      formatter = create(lang, options);
      cache.set(key, formatter);
    }
    return formatter;
  };
}

export const dateTimeFormat = cached(
  (lang, options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(lang, options),
);

export const relativeTimeFormat = cached(
  (lang, options: Intl.RelativeTimeFormatOptions) =>
    new Intl.RelativeTimeFormat(lang, options),
);

export const numberFormat = cached(
  (lang, options: Intl.NumberFormatOptions) =>
    new Intl.NumberFormat(lang, options),
);
