import { useEffect, useState } from 'react';
import { PageShell } from '../components/PageShell';
import { StaffLoginCard } from '../components/StaffLoginCard';
import { apiFetch, getAuth } from '../lib/api';

interface MapIncident {
  id: string;
  category: string;
  priority: string;
  status: string;
  snippet: string;
  location: {
    label: string | null;
    status: string;
    lat: number | null;
    lon: number | null;
    radius_m: number | null;
    geometry_type: string;
  } | null;
}

const COLORS: Record<string, string> = {
  critical: '#ef4444',
  high: '#AFDDFF',
  medium: '#ffffff',
  low: '#9ca3af',
};

export default function MapPage() {
  const [auth, setAuth] = useState(getAuth());
  const [items, setItems] = useState<MapIncident[]>([]);
  const [selected, setSelected] = useState<MapIncident | null>(null);

  const load = async () => {
    try {
      const res = await apiFetch<{ items: MapIncident[] }>('/incidents?simulated=false');
      setItems(res.items);
    } catch {
      setAuth(getAuth());
    }
  };

  useEffect(() => {
    if (auth.token) load();
  }, [auth.token]);

  const proj = (lat: number, lon: number): [number, number] => [
    ((lon - 68.0) / 29.5) * 600,
    ((37.5 - lat) / 31.0) * 700,
  ];

  return (
    <PageShell
      tag="[ ALL_INDIA // NATIONAL_ATLAS ]"
      title="Situational Map"
      subtitle="All-India incident overview. Dashed circles denote approximate/unresolved areas; solid dots denote confirmed point coordinates."
    >
      {!auth.token ? (
        <StaffLoginCard onSuccess={() => setAuth(getAuth())} />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 border border-white/20 p-4 bg-black">
            <svg viewBox="0 0 600 700" className="w-full h-[540px] border border-white/10 bg-[#05080b]" role="img" aria-label="All-India incidents map">
              {items
                .filter((i) => i.location && i.location.lat != null && i.location.lon != null)
                .map((i) => {
                  const [x, y] = proj(i.location!.lat!, i.location!.lon!);
                  const isArea = i.location!.geometry_type === 'area';
                  const color = COLORS[i.priority] || '#AFDDFF';
                  const r = isArea ? Math.max(12, ((i.location!.radius_m || 4000) / 111000) * (700 / 6)) : 7;
                  return (
                    <g
                      key={i.id}
                      tabIndex={0}
                      role="button"
                      aria-label={`${i.priority} ${i.category} at ${i.location!.label}`}
                      onClick={() => setSelected(i)}
                      className="cursor-pointer"
                    >
                      <circle
                        cx={x}
                        cy={y}
                        r={r}
                        fill={isArea ? 'none' : color}
                        stroke={color}
                        strokeWidth={2.5}
                        strokeDasharray={isArea ? '6 4' : undefined}
                      />
                    </g>
                  );
                })}
            </svg>
          </div>

          <div className="lg:col-span-5 space-y-4">
            {selected && (
              <div className="border border-[#AFDDFF] p-4 bg-[#AFDDFF]/10">
                <span className="font-manrope text-[12px] text-[#AFDDFF] uppercase">{selected.priority} · {selected.category}</span>
                <p className="font-manrope text-[14px] text-white mt-1">{selected.snippet || '[Redacted]'}</p>
                <p className="font-manrope text-[12px] text-white/60 mt-1">
                  {selected.location?.label} ({selected.location?.status})
                </p>
              </div>
            )}

            <div className="border border-white/20 p-4 space-y-2 max-h-[480px] overflow-y-auto">
              <span className="font-manrope text-[#AFDDFF] text-[12px] block mb-2">[ ACCESSIBLE_INCIDENT_LIST ]</span>
              {items.map((i) => (
                <button
                  key={i.id}
                  type="button"
                  onClick={() => setSelected(i)}
                  className="w-full text-left border border-white/15 p-3 hover:border-[#AFDDFF]"
                >
                  <div className="font-manrope text-[12px] text-[#AFDDFF]">
                    {i.priority.toUpperCase()} · {i.category} · {i.location?.status || 'unresolved'}
                  </div>
                  <div className="font-manrope text-[13px] text-white">{i.location?.label || 'Location unresolved'}</div>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </PageShell>
  );
}
