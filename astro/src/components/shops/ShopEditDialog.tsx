import React, { useEffect, useState } from 'react';
import type { ShopResponse, UpdateShopCommand } from '@/types';
import { updateShop } from '@/lib/services/shops';
import { formatShopName } from '@/lib/utils/formatting';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';

interface ShopEditDialogProps {
  shop: ShopResponse | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}

export const ShopEditDialog: React.FC<ShopEditDialogProps> = ({
  shop,
  open,
  onOpenChange,
  onSaved,
}) => {
  const [name, setName] = useState('');
  const [address, setAddress] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!shop || !open) {
      return;
    }
    setName(formatShopName(shop.name));
    setAddress(shop.address || '');
    setError(null);
  }, [shop, open]);

  if (!shop) {
    return null;
  }

  const handleSave = async () => {
    const trimmedName = name.trim();
    if (!trimmedName) {
      setError('Nazwa sklepu jest wymagana');
      return;
    }

    const patch: UpdateShopCommand = {};
    const currentName = shop.name.trim().toLowerCase();
    const nextName = trimmedName.toLowerCase();
    if (nextName !== currentName) {
      patch.name = trimmedName;
    }

    const currentAddress = shop.address || '';
    const nextAddress = address.trim();
    if (nextAddress !== currentAddress) {
      patch.address = nextAddress === '' ? null : nextAddress;
    }

    if (patch.name === undefined && patch.address === undefined) {
      onOpenChange(false);
      return;
    }

    setSaving(true);
    setError(null);
    try {
      await updateShop(shop.id, patch);
      onSaved();
      onOpenChange(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Nie udało się zapisać sklepu');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Edytuj sklep</DialogTitle>
          <DialogDescription>
            Zmiana nazwy lub adresu obowiązuje we wszystkich powiązanych paragonach.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <label htmlFor="shop-name" className="text-sm font-medium">
              Nazwa
            </label>
            <Input
              id="shop-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              disabled={saving}
              autoFocus
            />
          </div>
          <div className="space-y-2">
            <label htmlFor="shop-address" className="text-sm font-medium">
              Adres
            </label>
            <Input
              id="shop-address"
              value={address}
              onChange={(event) => setAddress(event.target.value)}
              disabled={saving}
              placeholder="Opcjonalnie"
            />
          </div>
          {error ? <p className="text-sm text-destructive">{error}</p> : null}
        </div>

        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={saving}
          >
            Anuluj
          </Button>
          <Button type="button" onClick={() => void handleSave()} disabled={saving}>
            {saving ? 'Zapisywanie…' : 'Zapisz'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
