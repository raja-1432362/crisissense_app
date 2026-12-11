import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import ControlPage from './pages/ControlPage';
import LandingPage from './pages/LandingPage';
import MapPage from './pages/MapPage';
import ReportPage from './pages/ReportPage';
import TrustPage from './pages/TrustPage';

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/report" element={<ReportPage />} />
        <Route path="/control" element={<ControlPage />} />
        <Route path="/map" element={<MapPage />} />
        <Route path="/trust" element={<TrustPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
