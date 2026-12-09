import React, { useMemo, useState } from 'react';
import type { BillItemResponse, CategoryResponse } from '@/types';
import { BillItemsTable } from './BillItemsTable';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { useCategories } from '@/components/hooks/useCategories';
import { computePaidTotal, parseDecimalInput } from '@/lib/bills/item-pricing';
import { sumDifference } from '@/lib/bills/sum-difference';
import type { ItemCreate, ItemWrite } from '@/lib/services/bills';

interface BillItemsSectionProps {
  items: BillItemResponse[];
  itemTotal: number;
  itemsSum: number | string | null;
  skip: number;
  limit: number;
  isLoading: boolean;
  totalAmount: number | string | null;
  onPageChange: (skip: number) => void;
  onSaveItem: (itemId: number, patch: ItemWrite) => Promise<void>;
  onCreateItem: (item: ItemCreate) => Promise<void>;
  onDeleteItem: (itemId: number) => Promise<void>;
}

export const BillItemsSection: React.FC<BillItemsSectionProps> = ({
  items,
  itemTotal,
  itemsSum,
  skip,
  limit,
  isLoading,
  totalAmount,
  onPageChange,
  onSaveItem,
  onCreateItem,
  onDeleteItem,
}) => {
  const [draft, setDraft] = useState({
    name: '',
    quantity: '1',
    unitPrice: '',
    discountAmount: '0',
    totalPrice: '',
    categoryId: '',
  });
  const [editing, setEditing] = useState<BillItemResponse | null>(null);
  const [editDraft, setEditDraft] = useState({
    name: '',
    quantity: '',
    unitPrice: '',
    discountAmount: '0',
    totalPrice: '',
    categoryId: '',
  });
  const { data: categories } = useCategories(0, 100);
  const categoryOptions = useMemo(() => flattenCategories(categories), [categories]);
  const [formError, setFormError] = useState<string | null>(null);
  const parsedItemsSum = useMemo(() => {
    if (itemsSum === null || itemsSum === undefined) {
      return null;
    }
    const parsed = typeof itemsSum === 'string' ? parseFloat(itemsSum) : itemsSum;
    return Number.isNaN(parsed) ? null : parsed;
  }, [itemsSum]);

  // Format amount
  const formatAmount = (amount: number | string | null): string => {
    if (amount === null || amount === undefined) {
      return '-';
    }
    const numAmount = typeof amount === 'string' ? parseFloat(amount) : amount;
    if (isNaN(numAmount)) {
      return '-';
    }
    return `${numAmount.toFixed(2)} PLN`;
  };

  const receiptTotal = useMemo(() => {
    if (totalAmount === null || totalAmount === undefined) {
      return null;
    }
    const parsed = typeof totalAmount === 'string' ? parseFloat(totalAmount) : totalAmount;
    return Number.isNaN(parsed) ? null : parsed;
  }, [totalAmount]);
  const difference = sumDifference(parsedItemsSum ?? Number.NaN, receiptTotal);
  const page = Math.floor(skip / Math.max(limit, 1)) + 1;
  const pageCount = Math.max(1, Math.ceil(itemTotal / Math.max(limit, 1)));

  const visibleDiscountSum = useMemo(() => {
    if (items.length !== itemTotal) {
      return 0;
    }
    const sum = items.reduce((acc, item) => {
      const value = parseFloat(item.discount_amount ?? '0');
      return Number.isFinite(value) && value > 0 ? acc + value : acc;
    }, 0);
    return Math.round(sum * 100) / 100;
  }, [items, itemTotal]);

  const startEdit = (item: BillItemResponse) => {
    setEditing(item);
    setEditDraft({
      name: item.index_name || item.candidate_name || item.original_text || '',
      quantity: item.quantity,
      unitPrice: item.unit_price,
      discountAmount: item.discount_amount ?? '0.00',
      totalPrice: item.total_price,
      categoryId: item.category_id ? String(item.category_id) : '',
    });
    setFormError(null);
  };

  const updateDraftPricing = (patch: {
    quantity?: string;
    unitPrice?: string;
    discountAmount?: string;
  }) => {
    setDraft((prev) => {
      const next = { ...prev, ...patch };
      const computed = computePaidTotal(
        next.quantity,
        next.unitPrice,
        next.discountAmount,
      );
      return computed !== null ? { ...next, totalPrice: computed } : next;
    });
  };

  const updateEditPricing = (patch: {
    quantity?: string;
    unitPrice?: string;
    discountAmount?: string;
  }) => {
    setEditDraft((prev) => {
      const next = { ...prev, ...patch };
      const computed = computePaidTotal(
        next.quantity,
        next.unitPrice,
        next.discountAmount,
      );
      return computed !== null ? { ...next, totalPrice: computed } : next;
    });
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">
          Pozycje paragonu ({itemTotal})
        </h2>
      </div>

      <form
        className="grid gap-2 md:grid-cols-3"
        onSubmit={(event) => {
          event.preventDefault();
          setFormError(null);
          void onCreateItem({
            name: draft.name,
            quantity: parseDecimalInput(draft.quantity),
            unit_price: parseDecimalInput(draft.unitPrice),
            discount_amount:
              draft.discountAmount.trim() === ''
                ? 0
                : parseDecimalInput(draft.discountAmount),
            total_price: parseDecimalInput(draft.totalPrice),
            category_id: draft.categoryId ? Number(draft.categoryId) : null,
          }).then(() => {
            setDraft({
              name: '',
              quantity: '1',
              unitPrice: '',
              discountAmount: '0',
              totalPrice: '',
              categoryId: '',
            });
          }).catch((error: unknown) => {
            setFormError(error instanceof Error ? error.message : 'Nie udało się dodać pozycji');
          });
        }}
      >
        <Input
          aria-label="Nazwa nowej pozycji"
          placeholder="Nazwa produktu"
          value={draft.name}
          onChange={(event) => setDraft({ ...draft, name: event.target.value })}
          required
        />
        <Input
          aria-label="Ilość"
          inputMode="decimal"
          value={draft.quantity}
          onChange={(event) => updateDraftPricing({ quantity: event.target.value })}
          required
        />
        <Input
          aria-label="Cena jednostkowa"
          inputMode="decimal"
          placeholder="Cena jedn."
          value={draft.unitPrice}
          onChange={(event) => updateDraftPricing({ unitPrice: event.target.value })}
          required
        />
        <Input
          aria-label="Rabat nowej pozycji"
          inputMode="decimal"
          placeholder="Rabat"
          value={draft.discountAmount}
          onChange={(event) =>
            updateDraftPricing({ discountAmount: event.target.value })
          }
        />
        <Input
          aria-label="Cena całkowita"
          inputMode="decimal"
          placeholder="Cena całk."
          value={draft.totalPrice}
          onChange={(event) => setDraft({ ...draft, totalPrice: event.target.value })}
          required
        />
        <CategorySelect
          label="Kategoria nowej pozycji"
          value={draft.categoryId}
          options={categoryOptions}
          onChange={(categoryId) => setDraft({ ...draft, categoryId })}
        />
        <Button type="submit">Dodaj pozycję</Button>
      </form>

      {editing && (
        <form
          className="grid gap-2 md:grid-cols-3"
          onSubmit={(event) => {
            event.preventDefault();
            setFormError(null);
            void onSaveItem(editing.id, {
              name: editDraft.name,
              quantity: parseDecimalInput(editDraft.quantity),
              unit_price: parseDecimalInput(editDraft.unitPrice),
              discount_amount:
                editDraft.discountAmount.trim() === ''
                  ? 0
                  : parseDecimalInput(editDraft.discountAmount),
              total_price: parseDecimalInput(editDraft.totalPrice),
              category_id: editDraft.categoryId ? Number(editDraft.categoryId) : null,
            }).then(() => setEditing(null)).catch((error: unknown) => {
              setFormError(error instanceof Error ? error.message : 'Nie udało się zapisać pozycji');
            });
          }}
        >
          <Input
            aria-label="Nazwa pozycji"
            value={editDraft.name}
            onChange={(event) => setEditDraft({ ...editDraft, name: event.target.value })}
            required
          />
          <Input
            aria-label="Ilość pozycji"
            inputMode="decimal"
            value={editDraft.quantity}
            onChange={(event) => updateEditPricing({ quantity: event.target.value })}
            required
          />
          <Input
            aria-label="Cena jednostkowa pozycji"
            inputMode="decimal"
            value={editDraft.unitPrice}
            onChange={(event) => updateEditPricing({ unitPrice: event.target.value })}
            required
          />
          <Input
            aria-label="Rabat pozycji"
            inputMode="decimal"
            placeholder="Rabat"
            value={editDraft.discountAmount}
            onChange={(event) =>
              updateEditPricing({ discountAmount: event.target.value })
            }
          />
          <Input
            aria-label="Cena całkowita pozycji"
            inputMode="decimal"
            value={editDraft.totalPrice}
            onChange={(event) => setEditDraft({ ...editDraft, totalPrice: event.target.value })}
            required
          />
          <CategorySelect
            label="Kategoria pozycji"
            value={editDraft.categoryId}
            options={categoryOptions}
            onChange={(categoryId) => setEditDraft({ ...editDraft, categoryId })}
          />
          <Button type="submit">Zapisz pozycję</Button>
        </form>
      )}
      {formError && <p className="text-sm text-destructive">{formError}</p>}

      <BillItemsTable
        items={items}
        isLoading={isLoading}
        onEdit={startEdit}
        onDelete={(item) => {
          setFormError(null);
          void onDeleteItem(item.id).catch((error: unknown) => {
            setFormError(error instanceof Error ? error.message : 'Nie udało się usunąć pozycji');
          });
        }}
      />

      {pageCount > 1 && (
        <div className="flex items-center justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page <= 1 || isLoading}
            onClick={() => onPageChange(Math.max(0, skip - limit))}
          >
            Poprzednia
          </Button>
          <span className="text-sm text-muted-foreground">
            Strona {page} z {pageCount}
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page >= pageCount || isLoading}
            onClick={() => onPageChange(skip + limit)}
          >
            Następna
          </Button>
        </div>
      )}

      {!isLoading && itemTotal > 0 && parsedItemsSum !== null && (
        <div className="flex flex-col items-end gap-2">
          {visibleDiscountSum > 0 && (
            <div className="text-right text-sm text-emerald-600 dark:text-emerald-400">
              <span>Rabaty pozycji: </span>
              <span className="font-medium">−{formatAmount(visibleDiscountSum)}</span>
            </div>
          )}
          <div className="text-right">
            <span className="text-sm text-muted-foreground">Suma pozycji: </span>
            <span className="font-medium">{formatAmount(parsedItemsSum)}</span>
          </div>
          {totalAmount !== null && totalAmount !== undefined && (
            <>
              <div className="text-right">
                <span className="text-sm text-muted-foreground">Suma paragonu: </span>
                <span className="font-medium">{formatAmount(totalAmount)}</span>
              </div>
              {difference !== null && Math.abs(difference) >= 0.01 && (
                <div className="text-right text-sm text-yellow-600 dark:text-yellow-400">
                  Różnica: {formatAmount(difference)}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
};

function flattenCategories(
  nodes: CategoryResponse[],
  prefix = '',
): Array<{ id: number; name: string }> {
  return nodes.flatMap((node) => {
    const name = prefix ? `${prefix} / ${node.name}` : node.name;
    return [{ id: node.id, name }, ...flattenCategories(node.children ?? [], name)];
  });
}

function CategorySelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Array<{ id: number; name: string }>;
  onChange: (value: string) => void;
}) {
  return (
    <select
      aria-label={label}
      className="border-input h-9 w-full rounded-md border bg-transparent px-3 text-sm"
      value={value}
      onChange={(event) => onChange(event.target.value)}
    >
      <option value="">Bez kategorii</option>
      {options.map((option) => (
        <option key={option.id} value={option.id}>
          {option.name}
        </option>
      ))}
    </select>
  );
}
