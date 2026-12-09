import { describe, expect, it } from 'vitest';
import {
  computePaidTotal,
  formatDiscountAmount,
  parseDecimalInput,
} from './item-pricing';

describe('item-pricing', () => {
  it('computes paid total for Bill 139 butter (2 x 5.99 - 3.00 = 8.98)', () => {
    expect(computePaidTotal('2', '5.99', '3.00')).toBe('8.98');
  });

  it('supports Polish decimal commas and non-divisible multi-buy promos', () => {
    expect(computePaidTotal('3', '4,99', '5,00')).toBe('9.97');
  });

  it('defaults empty discount to zero', () => {
    expect(computePaidTotal('2', '5.99', '')).toBe('11.98');
  });

  it('clamps full-price gratis discount to 0.00', () => {
    expect(computePaidTotal('1', '5.99', '5.99')).toBe('0.00');
  });

  it('returns null for invalid or negative inputs', () => {
    expect(computePaidTotal('0', '5.99', '0')).toBeNull();
    expect(computePaidTotal('2', '5.99', '-1')).toBeNull();
    expect(computePaidTotal('2', '', '0')).toBeNull();
  });

  it('parses decimal inputs with dot or comma', () => {
    expect(parseDecimalInput('3,50')).toBe(3.5);
    expect(parseDecimalInput('3.50')).toBe(3.5);
    expect(Number.isNaN(parseDecimalInput(''))).toBe(true);
  });

  it('formats positive discounts with a minus sign and hides zero', () => {
    expect(formatDiscountAmount('3.00')).toBe('−3.00 PLN');
    expect(formatDiscountAmount('0.00')).toBeNull();
    expect(formatDiscountAmount(null)).toBeNull();
  });
});
