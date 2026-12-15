import type { APIRoute } from 'astro';
import { z } from 'zod';
import { proxyBackend } from '@/lib/server/backend-proxy';

export const prerender = false;

const ShopIdSchema = z.coerce.number().int().positive();

const ShopPatchSchema = z
  .object({
    name: z.string().trim().min(1).max(255).optional(),
    address: z.string().trim().max(255).nullable().optional(),
  })
  .refine((value) => value.name !== undefined || value.address !== undefined, {
    message: 'Brak zmian',
  });

export const PATCH: APIRoute = async ({ params, request, cookies }) => {
  const shopId = ShopIdSchema.safeParse(params.id);
  if (!shopId.success) {
    return new Response(
      JSON.stringify({ success: false, message: 'Nieprawidłowe ID sklepu' }),
      {
        status: 400,
        headers: { 'Content-Type': 'application/json' },
      },
    );
  }

  const body: unknown = await request.json().catch(() => null);
  const parsed = ShopPatchSchema.safeParse(body);
  if (!parsed.success) {
    return new Response(
      JSON.stringify({ success: false, message: 'Nieprawidłowe dane' }),
      {
        status: 400,
        headers: { 'Content-Type': 'application/json' },
      },
    );
  }

  const patch: { name?: string; address?: string | null } = {};
  if (parsed.data.name !== undefined) {
    patch.name = parsed.data.name;
  }
  if (parsed.data.address !== undefined) {
    patch.address = parsed.data.address === '' ? null : parsed.data.address;
  }

  return proxyBackend(cookies, `/api/shops/${shopId.data}`, 'PATCH', patch);
};
