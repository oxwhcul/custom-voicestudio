import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({
  api: vi.fn(),
}));

vi.mock('@/lib/api/client', async () => {
  const actual = await vi.importActual<typeof import('@/lib/api/client')>('@/lib/api/client');
  return { ...actual, apiJson: mocks.api };
});

import { MemoryBench } from './memory-bench';

beforeEach(() => {
  mocks.api.mockReset();
});

it('renders available engines, starts benchtest, and displays results', async () => {
  mocks.api.mockImplementation(async (path: string, init?: RequestInit) => {
    if (path === '/api/settings/perf/memory-bench' && init?.method === 'POST') {
      return {
        status: 'started',
        running: true,
        current_engine: 'omnivoice',
        results: [],
        error: null,
        available_engines: ['omnivoice', 'cosyvoice-gguf'],
        free_ram_mb: 6144,
        gpu_available: true,
      };
    }
    return {
      running: false,
      current_engine: null,
      results: [
        {
          engine: 'omnivoice',
          status: 'ok',
          reason: null,
          peak_ram_mb: 2450,
          delta_ram_mb: 2100,
          peak_vram_mb: 2396,
          delta_vram_mb: 2100,
          duration_s: 3.4,
        },
      ],
      error: null,
      available_engines: ['omnivoice', 'cosyvoice-gguf'],
      free_ram_mb: 6144,
      gpu_available: true,
    };
  });

  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryBench />
    </QueryClientProvider>,
  );

  const btn = await screen.findByRole('button', { name: /Run Benchtest/i });
  await waitFor(() => expect(btn).toBeEnabled());
  expect(screen.getByText('2450 MiB')).toBeInTheDocument();
  expect(screen.getByText('2396 MiB')).toBeInTheDocument();

  fireEvent.click(btn);
  await waitFor(() =>
    expect(mocks.api).toHaveBeenCalledWith('/api/settings/perf/memory-bench', {
      method: 'POST',
      body: JSON.stringify({}),
    }),
  );
});
