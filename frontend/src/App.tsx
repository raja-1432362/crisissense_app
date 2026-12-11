import { Suspense, lazy } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import LandingPage from './pages/LandingPage';

const ReportPage = lazy(() => import('./pages/ReportPage'));
const ControlPage = lazy(() => import('./pages/ControlPage'));
const MapPage = lazy(() => import('./pages/MapPage'));
const TrustPage = lazy(() => import('./pages/TrustPage'));

export default function App() {
  return (
    <BrowserRouter>
      <Suspense fallback={<div className="min-h-screen bg-black" />}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/report" element={<ReportPage />} />
          <Route path="/control" element={<ControlPage />} />
          <Route path="/map" element={<MapPage />} />
          <Route path="/trust" element={<TrustPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}
