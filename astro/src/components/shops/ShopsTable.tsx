import React from 'react';
import type { ShopResponse } from '@/types';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Pencil } from "lucide-react";
import { formatShopName } from '@/lib/utils/formatting';

interface ShopsTableProps {
  data: ShopResponse[];
  isLoading: boolean;
  onEdit: (shop: ShopResponse) => void;
}

export const ShopsTable: React.FC<ShopsTableProps> = ({ data, isLoading, onEdit }) => {
  if (isLoading) {
    return (
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Nazwa</TableHead>
              <TableHead className="hidden md:table-cell">Adres</TableHead>
              <TableHead className="text-right">Paragony</TableHead>
              <TableHead className="w-[72px]">Akcje</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {Array.from({ length: 5 }).map((_, index) => (
              <TableRow key={index}>
                <TableCell><Skeleton className="h-4 w-[200px]" /></TableCell>
                <TableCell className="hidden md:table-cell"><Skeleton className="h-4 w-[300px]" /></TableCell>
                <TableCell className="text-right"><Skeleton className="h-4 w-[50px] ml-auto" /></TableCell>
                <TableCell><Skeleton className="h-8 w-8" /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    );
  }

  if (!data || data.length === 0) {
    return (
      <div className="rounded-md border p-8 text-center text-muted-foreground">
        Nie znaleziono sklepów spełniających kryteria.
      </div>
    );
  }

  return (
    <div className="rounded-md border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Nazwa</TableHead>
            <TableHead className="hidden md:table-cell">Adres</TableHead>
            <TableHead className="text-right">Paragony</TableHead>
            <TableHead className="w-[72px]">Akcje</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.map((shop) => (
            <TableRow key={shop.id}>
              <TableCell className="font-medium">{formatShopName(shop.name)}</TableCell>
              <TableCell className="hidden md:table-cell">
                {shop.address || "-"}
              </TableCell>
              <TableCell className="text-right">{shop.bills_count}</TableCell>
              <TableCell>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  aria-label={`Edytuj sklep ${formatShopName(shop.name)}`}
                  onClick={() => onEdit(shop)}
                >
                  <Pencil className="h-3 w-3" />
                </Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
};
