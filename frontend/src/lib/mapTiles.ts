export type TileMode = 'road' | 'sat' | 'topo';

const MAPTILER_KEY = (import.meta.env.VITE_MAPTILER_KEY as string | undefined) || '';

export function getTileConfig(mode: TileMode): { url: string; attribution: string; maxZoom: number } {
  if (MAPTILER_KEY) {
    const mapTilerMap: Record<TileMode, { url: string; attr: string }> = {
      road: {
        url: `https://api.maptiler.com/maps/streets-v2/{z}/{x}/{y}.png?key=${MAPTILER_KEY}`,
        attr: '&copy; MapTiler &copy; OpenStreetMap contributors',
      },
      sat: {
        url: `https://api.maptiler.com/maps/hybrid/{z}/{x}/{y}.jpg?key=${MAPTILER_KEY}`,
        attr: '&copy; MapTiler &copy; OpenStreetMap contributors',
      },
      topo: {
        url: `https://api.maptiler.com/maps/topo-v2/{z}/{x}/{y}.png?key=${MAPTILER_KEY}`,
        attr: '&copy; MapTiler &copy; OpenStreetMap contributors',
      },
    };
    return { url: mapTilerMap[mode].url, attribution: mapTilerMap[mode].attr, maxZoom: 19 };
  }

  // Keyless, zero-config Google-Maps-style Esri layers (no API key required)
  const esriMap: Record<TileMode, { url: string; attribution: string; maxZoom: number }> = {
    road: {
      url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
      attribution: '&copy; Esri, HERE, Garmin, OpenStreetMap contributors',
      maxZoom: 18,
    },
    sat: {
      url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
      attribution: '&copy; Esri, Maxar, Earthstar Geographics',
      maxZoom: 18,
    },
    topo: {
      url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}',
      attribution: '&copy; Esri, HERE, Garmin, USGS',
      maxZoom: 18,
    },
  };
  return esriMap[mode];
}
