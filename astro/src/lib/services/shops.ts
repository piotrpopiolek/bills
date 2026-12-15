import type {
  ShopsQueryParams,
  ShopListResponse,
  ShopResponse,
  UpdateShopCommand,
  ApiResponse,
} from '../../types';
import { apiFetch } from '../api-client';

async function readProxy<T>(response: Response, fallback: string): Promise<T> {
  const body: { success?: boolean; message?: string; data?: T } = await response
    .json()
    .catch(() => ({}));
  if (!response.ok || body.success === false) {
    throw new Error(body.message || fallback);
  }
  return body.data as T;
}

export const getShops = async (params: ShopsQueryParams): Promise<ShopListResponse> => {
  const queryParams = new URLSearchParams();
  
  if (params.search) {
    queryParams.append('search', params.search);
  }
  
  // Default limit to 10 if not specified
  const limit = params.limit || 10;
  queryParams.append('limit', limit.toString());
  
  // Use skip directly (default to 0)
  const skip = params.skip ?? 0;
  queryParams.append('skip', skip.toString());

  try {
    const response = await apiFetch(`/api/shops?${queryParams.toString()}`);
    
    if (!response.ok) {
      throw new Error(`API error: ${response.status}`);
    }

    const data: ApiResponse<ShopListResponse> | ShopListResponse = await response.json();
    
    // Handle both wrapped ApiResponse and direct response for flexibility
    if ('data' in data && 'success' in data) {
        if (!data.success) {
            throw new Error(data.message || 'Failed to fetch shops');
        }
        return data.data;
    }
    
    return data as ShopListResponse;
  } catch (error) {
    console.error('Error fetching shops:', error);
    throw error;
  }
};

export const updateShop = async (
  shopId: number,
  patch: UpdateShopCommand,
): Promise<ShopResponse> => {
  const response = await apiFetch(`/api/shops/${shopId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  });
  return readProxy<ShopResponse>(response, 'Nie udało się zapisać sklepu');
};

