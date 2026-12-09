export function parseDecimalInput(raw: string): number {
  const normalized = raw.trim().replace(',', '.');
  if (normalized === '') {
    return Number.NaN;
  }
  return Number(normalized);
}

export function computePaidTotal(
  quantity: string,
  unitPrice: string,
  discountAmount: string,
): string | null {
  const qty = parseDecimalInput(quantity);
  const unit = parseDecimalInput(unitPrice);
  const discount =
    discountAmount.trim() === '' ? 0 : parseDecimalInput(discountAmount);
  if (
    !Number.isFinite(qty) ||
    !Number.isFinite(unit) ||
    !Number.isFinite(discount) ||
    qty <= 0 ||
    unit < 0 ||
    discount < 0
  ) {
    return null;
  }
  const paid = Math.max(0, Math.round((qty * unit - discount) * 100) / 100);
  return paid.toFixed(2);
}

export function formatDiscountAmount(
  value: string | number | null | undefined,
): string | null {
  if (value === null || value === undefined) {
    return null;
  }
  const num = typeof value === 'string' ? parseFloat(value) : value;
  if (!Number.isFinite(num) || num <= 0) {
    return null;
  }
  return `−${num.toFixed(2)} PLN`;
}
