import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ActivityIcon, PlayIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '@/components/ui/button';
import { apiJson, describeError } from '@/lib/api/client';
import { SettingsRow, SettingsSection } from './settings-layout';

export interface MemoryBenchResult {
  engine: string;
  status: 'ok' | 'skipped' | 'error';
  reason?: string | null;
  peak_ram_mb?: number | null;
  delta_ram_mb?: number | null;
  peak_vram_mb?: number | null;
  delta_vram_mb?: number | null;
  duration_s?: number | null;
}

export interface MemoryBenchState {
  running: boolean;
  current_engine: string | null;
  results: MemoryBenchResult[];
  error: string | null;
  available_engines: string[];
  free_ram_mb: number | null;
  gpu_available: boolean;
}

function fmtMb(val: number | null | undefined): string {
  return val == null ? '—' : `${Math.round(val)} MiB`;
}

export function MemoryBench() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [selectedEngine, setSelectedEngine] = useState<string>('all');
  const [actionError, setActionError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const query = useQuery({
    queryKey: ['settings', 'perf', 'memory-bench'],
    queryFn: ({ signal }) =>
      apiJson<MemoryBenchState>('/api/settings/perf/memory-bench', { signal }),
    refetchInterval: (q) => (q.state.data?.running ? 2000 : false),
  });

  const data = query.data;
  const engines = data?.available_engines ?? [];
  const results = data?.results ?? [];
  const running = Boolean(data?.running);

  async function runBench() {
    setActionError(null);
    setStarting(true);
    try {
      const body =
        selectedEngine === 'all' ? {} : { engines: [selectedEngine] };
      await apiJson<MemoryBenchState>('/api/settings/perf/memory-bench', {
        method: 'POST',
        body: JSON.stringify(body),
      });
      await qc.invalidateQueries({ queryKey: ['settings', 'perf', 'memory-bench'] });
    } catch (err) {
      setActionError(describeError(err));
    } finally {
      setStarting(false);
    }
  }

  return (
    <SettingsSection
      icon={ActivityIcon}
      title={t('settings.memory_bench_title', 'Memory & VRAM Benchtest')}
    >
      <SettingsRow
        id="memory-bench-runner"
        title={t('settings.memory_bench_run_label', 'Measure per-model footprint')}
        description={t(
          'settings.memory_bench_note',
          'Runs one engine at a time in an isolated subprocess with a free-RAM safety floor so you can verify RAM and VRAM usage on your machine.',
        )}
      >
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label={t('settings.memory_bench_engine_select', 'Benchtest engine')}
            className="h-8 rounded-md border border-input bg-background px-2 text-xs"
            value={selectedEngine}
            disabled={running || starting}
            onChange={(e) => setSelectedEngine(e.target.value)}
          >
            <option value="all">{t('settings.memory_bench_all', 'All engines')}</option>
            {engines.map((eid) => (
              <option key={eid} value={eid}>
                {eid}
              </option>
            ))}
          </select>
          <Button
            size="sm"
            disabled={running || starting || engines.length === 0}
            onClick={() => void runBench()}
          >
            <PlayIcon className="mr-1.5 h-3.5 w-3.5" />
            {running
              ? t('settings.memory_bench_running', 'Running…')
              : t('settings.memory_bench_start', 'Run Benchtest')}
          </Button>
        </div>
      </SettingsRow>

      {(data?.free_ram_mb != null || running) && (
        <div className="px-4 pb-2 text-xs text-muted-foreground">
          {data?.free_ram_mb != null && (
            <span>
              {t('settings.memory_bench_free_ram', 'Free RAM')}: {Math.round(data.free_ram_mb)} MiB
              {' · '}
              {data.gpu_available
                ? t('settings.memory_bench_gpu_yes', 'CUDA GPU detected')
                : t('settings.memory_bench_gpu_no', 'No CUDA GPU (CPU RAM only)')}
            </span>
          )}
          {running && data?.current_engine && (
            <span className="ml-2 font-medium text-foreground">
              — {t('settings.memory_bench_testing', 'Testing')}: {data.current_engine}
            </span>
          )}
        </div>
      )}

      {actionError && (
        <p role="alert" className="px-4 pb-3 text-xs text-destructive">
          {actionError}
        </p>
      )}

      {results.length > 0 && (
        <div className="overflow-x-auto px-4 pb-4">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b text-muted-foreground">
                <th className="py-1.5 pr-3 font-medium">Engine</th>
                <th className="py-1.5 pr-3 font-medium">Status</th>
                <th className="py-1.5 pr-3 font-medium">Peak RAM</th>
                <th className="py-1.5 pr-3 font-medium">Delta RAM</th>
                <th className="py-1.5 pr-3 font-medium">Peak VRAM</th>
                <th className="py-1.5 font-medium">Time</th>
              </tr>
            </thead>
            <tbody>
              {results.map((r) => (
                <tr key={r.engine} className="border-b last:border-b-0">
                  <td className="py-1.5 pr-3 font-mono">{r.engine}</td>
                  <td className="py-1.5 pr-3">
                    {r.status}
                    {r.reason ? ` (${r.reason})` : ''}
                  </td>
                  <td className="py-1.5 pr-3 tabular-nums">{fmtMb(r.peak_ram_mb)}</td>
                  <td className="py-1.5 pr-3 tabular-nums">{fmtMb(r.delta_ram_mb)}</td>
                  <td className="py-1.5 pr-3 tabular-nums">{fmtMb(r.peak_vram_mb)}</td>
                  <td className="py-1.5 tabular-nums">
                    {r.duration_s == null ? '—' : `${r.duration_s.toFixed(1)}s`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </SettingsSection>
  );
}
