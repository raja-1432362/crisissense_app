import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useEffect, useRef } from 'react';
import { getTileConfig } from '../lib/mapTiles';

export default function LocationPickerMap({
  gps,
  onPick,
}: {
  gps: { lat: number; lon: number; accuracy_m?: number } | null;
  onPick: (coords: { lat: number; lon: number }) => void;
}) {
  const elRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markerRef = useRef<L.CircleMarker | null>(null);

  useEffect(() => {
    if (!elRef.current || mapRef.current) return;
    const map = L.map(elRef.current, {
      center: gps ? [gps.lat, gps.lon] : [22.5, 79.0],
      zoom: gps ? 13 : 5,
      zoomControl: true,
      preferCanvas: true,
    });
    const cfg = getTileConfig('road');
    L.tileLayer(cfg.url, {
      attribution: cfg.attribution,
      maxZoom: cfg.maxZoom,
      updateWhenIdle: true,
    }).addTo(map);

    map.on('click', (e: L.LeafletMouseEvent) => {
      onPick({ lat: Number(e.latlng.lat.toFixed(5)), lon: Number(e.latlng.lng.toFixed(5)) });
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !gps) return;
    if (markerRef.current) {
      markerRef.current.setLatLng([gps.lat, gps.lon]);
    } else {
      markerRef.current = L.circleMarker([gps.lat, gps.lon], {
        radius: 8,
        color: '#000',
        weight: 2,
        fillColor: '#ef4444',
        fillOpacity: 1,
      })
        .bindTooltip('Pinned Incident Location')
        .addTo(map);
    }
    map.setView([gps.lat, gps.lon], Math.max(map.getZoom(), 12), { animate: true });
  }, [gps]);

  return (
    <div className="mt-3 border border-white/20">
      <div className="px-3 py-1.5 bg-white/[0.04] font-manrope text-[11px] text-white/70 flex justify-between">
        <span>Interactive Pin Map (click anywhere on the map to set exact coordinates)</span>
        {gps && (
          <span className="text-[#AFDDFF]">
            {gps.lat.toFixed(4)}, {gps.lon.toFixed(4)}
          </span>
        )}
      </div>
      <div ref={elRef} className="w-full h-[220px] bg-black" />
    </div>
  );
}
