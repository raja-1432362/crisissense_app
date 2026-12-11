import { Menu, MessageSquare, Moon, Shield, Sun, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { apiFetch, getAuth } from '../lib/api';

const NAV_ITEMS = [
  { number: '01', label: 'CITIZEN_REPORT', path: '/report', delay: '350ms' },
  { number: '02', label: 'CONTROL_ROOM', path: '/control', delay: '450ms' },
  { number: '03', label: 'LIVE_MAP', path: '/map', delay: '550ms' },
  { number: '04', label: 'TRUST_CENTER', path: '/trust', delay: '650ms' },
];

export function TopNav({ absolute = true }: { absolute?: boolean }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatQ, setChatQ] = useState('');
  const [chatErr, setChatErr] = useState('');
  const [chatHistory, setChatHistory] = useState<{ q: string; a: string }[]>([]);
  const [online, setOnline] = useState(typeof navigator !== 'undefined' ? navigator.onLine : true);
  const [lightMode, setLightMode] = useState(() => {
    try {
      return localStorage.getItem('cs-theme') === 'light';
    } catch {
      return false;
    }
  });
  const auth = getAuth();

  useEffect(() => {
    document.documentElement.classList.toggle('light-mode', lightMode);
    try {
      localStorage.setItem('cs-theme', lightMode ? 'light' : 'dark');
    } catch {
      /* ignore storage errors */
    }
  }, [lightMode]);
  const navigate = useNavigate();
  const { pathname } = useLocation();

  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener('online', on);
    window.addEventListener('offline', off);
    return () => {
      window.removeEventListener('online', on);
      window.removeEventListener('offline', off);
    };
  }, []);

  const go = (path: string) => {
    setMenuOpen(false);
    navigate(path);
  };

  return (
    <>
      <nav
        aria-label="Primary navigation"
        className={`${
          absolute ? 'absolute top-0 left-0' : 'relative'
        } w-full z-30 flex items-center px-5 md:px-[35px] py-5 md:py-[27px]`}
      >
        <div className="flex items-center gap-[40px]">
          <button
            type="button"
            onClick={() => go('/')}
            className={`font-graphik text-white text-[18px] md:text-[21px] leading-[21px] whitespace-nowrap text-left ${
              absolute ? 'anim-fade-up' : ''
            }`}
            style={absolute ? { animationDelay: '200ms' } : undefined}
          >
            CRISISSENSE // IN
          </button>

          <div className="hidden lg:flex items-center gap-[40px]">
            {NAV_ITEMS.map((item) => {
              const active = pathname === item.path;
              return (
                <button
                  key={item.number}
                  type="button"
                  onClick={() => go(item.path)}
                  aria-current={active ? 'page' : undefined}
                  className={`flex items-center gap-[3px] ${absolute ? 'anim-fade-up' : ''}`}
                  style={absolute ? { animationDelay: item.delay } : undefined}
                >
                  <span className="font-manrope text-[#AFDDFF]/80 text-[13px] leading-[15.6px]">
                    {item.number}.
                  </span>
                  <span
                    className={`font-manrope text-[13px] leading-[15.6px] cursor-pointer transition-colors ${
                      active ? 'text-[#AFDDFF]' : 'text-white hover:text-[#AFDDFF]'
                    }`}
                  >
                    {item.label}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div
          className="hidden lg:flex items-center gap-[12px] ml-auto anim-slide-right"
          style={{ animationDelay: '600ms' }}
        >
          <Shield className="w-[15px] h-[15px] text-white" strokeWidth={1.5} />
          <span className="font-manrope text-white text-[13px] leading-[15.6px]">IN-NATIONAL</span>
          <span className="font-manrope text-[#AFDDFF] text-[13px] leading-[15.6px]">
            {online ? '[ ONLINE ]' : '[ OFFLINE ]'}
          </span>
          <span className="font-manrope text-white text-[13px] leading-[15.6px] ml-[20px]">STATUS:</span>
          <span className="font-manrope bg-[#AFDDFF] rounded-[3px] px-[5px] py-[2px] text-black text-[13px] leading-[15.6px]">
            SRS_V1.1_READY
          </span>
          <button
            type="button"
            onClick={() => setLightMode((v) => !v)}
            aria-label={lightMode ? 'Switch to dark mode' : 'Switch to light mode'}
            className="border border-white/25 text-white px-2 py-1 font-manrope text-[12px] flex items-center gap-1 hover:border-[#AFDDFF]"
          >
            {lightMode ? <Moon className="w-3.5 h-3.5" /> : <Sun className="w-3.5 h-3.5" />}
          </button>
          <button
            type="button"
            onClick={() => setChatOpen((v) => !v)}
            className="ml-2 border border-[#AFDDFF]/70 text-[#AFDDFF] px-2.5 py-1 font-manrope text-[12px] flex items-center gap-1.5 hover:bg-[#AFDDFF] hover:text-black transition-colors"
          >
            <MessageSquare className="w-3.5 h-3.5" />
            AI Chat
          </button>
        </div>

        <button
          type="button"
          onClick={() => setMenuOpen((v) => !v)}
          aria-label="Toggle menu"
          aria-expanded={menuOpen}
          className="lg:hidden ml-auto relative w-[40px] h-[40px] flex items-center justify-center anim-fade-in"
          style={{ animationDelay: '400ms' }}
        >
          <span
            className={`absolute transition-all duration-300 ease-[cubic-bezier(0.76,0,0.24,1)] ${
              menuOpen ? 'opacity-0 rotate-90 scale-50' : 'opacity-100 rotate-0 scale-100'
            }`}
          >
            <Menu className="w-[22px] h-[22px] text-white" strokeWidth={1.5} />
          </span>
          <span
            className={`absolute transition-all duration-300 ease-[cubic-bezier(0.76,0,0.24,1)] ${
              menuOpen ? 'opacity-100 rotate-0 scale-100' : 'opacity-0 -rotate-90 scale-50'
            }`}
          >
            <X className="w-[22px] h-[22px] text-white" strokeWidth={1.5} />
          </span>
        </button>
      </nav>

      {/* Mobile menu overlay */}
      <div
        className={`fixed inset-0 z-50 lg:hidden transition-all duration-500 ease-[cubic-bezier(0.76,0,0.24,1)] ${
          menuOpen ? 'visible' : 'invisible'
        }`}
      >
        <div
          onClick={() => setMenuOpen(false)}
          className={`absolute inset-0 bg-black/90 backdrop-blur-md transition-opacity duration-500 ease-[cubic-bezier(0.76,0,0.24,1)] ${
            menuOpen ? 'opacity-100' : 'opacity-0'
          }`}
        />
        <div
          className={`relative h-full flex flex-col px-5 pt-24 pb-10 transition-all duration-500 ease-[cubic-bezier(0.76,0,0.24,1)] ${
            menuOpen ? 'opacity-100 translate-y-0' : 'opacity-0 -translate-y-4'
          }`}
        >
          <button
            type="button"
            onClick={() => setMenuOpen(false)}
            aria-label="Close menu"
            className="absolute top-5 right-5 w-[40px] h-[40px] flex items-center justify-center"
          >
            <X className="w-[22px] h-[22px] text-white" strokeWidth={1.5} />
          </button>

          <div className="flex flex-col gap-8">
            {NAV_ITEMS.map((item, i) => (
              <button
                key={item.number}
                type="button"
                onClick={() => go(item.path)}
                className={`flex items-center gap-3 text-left transition-all duration-500 ease-[cubic-bezier(0.76,0,0.24,1)] ${
                  menuOpen ? 'opacity-100 translate-x-0' : 'opacity-0 -translate-x-6'
                }`}
                style={{ transitionDelay: menuOpen ? `${150 + i * 75}ms` : '0ms' }}
              >
                <span className="font-manrope text-[#AFDDFF]/80 text-[14px] leading-[1]">{item.number}.</span>
                <span className="font-manrope text-white text-[28px] leading-[1.2] tracking-tight">
                  {item.label}
                </span>
              </button>
            ))}
          </div>

          <div
            className={`mt-auto pt-10 border-t border-white/10 transition-all duration-500 ease-[cubic-bezier(0.76,0,0.24,1)] ${
              menuOpen ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-4'
            }`}
            style={{ transitionDelay: menuOpen ? '450ms' : '0ms' }}
          >
            <div className="flex items-center gap-[10px] mb-3">
              <Shield className="w-[15px] h-[15px] text-white" strokeWidth={1.5} />
              <span className="font-manrope text-white text-[13px] leading-[15.6px]">IN-NATIONAL</span>
              <span className="font-manrope text-[#AFDDFF] text-[13px] leading-[15.6px]">
                {online ? '[ ONLINE ]' : '[ OFFLINE ]'}
              </span>
            </div>
            <div className="flex items-center gap-[8px]">
              <span className="font-manrope text-white text-[13px] leading-[15.6px]">STATUS:</span>
              <span className="font-manrope bg-[#AFDDFF] rounded-[3px] px-[5px] py-[2px] text-black text-[13px] leading-[15.6px]">
                SRS_V1.1_READY
              </span>
            </div>
          </div>
        </div>
      </div>

      {chatOpen && (
        <div className="fixed bottom-5 right-5 z-50 w-[min(400px,92vw)] border border-[#AFDDFF] bg-black p-4 space-y-3 shadow-2xl">
          <div className="flex items-center justify-between border-b border-white/15 pb-2">
            <span className="font-manrope text-[#AFDDFF] text-[12px]">[ AI_COMMAND_COPILOT // LIVE_DB ]</span>
            <button type="button" onClick={() => setChatOpen(false)} className="text-[11px] border border-white/25 px-2 py-0.5 text-white">
              Close
            </button>
          </div>
          {!auth.token ? (
            <div className="space-y-2">
              <p className="font-manrope text-[12px] text-white/70">
                Sign in as an authorized operator/admin in the Control Room to query live incidents with AI Command Copilot.
              </p>
              <button
                type="button"
                onClick={() => {
                  setChatOpen(false);
                  navigate('/control');
                }}
                className="bg-[#AFDDFF] text-black px-3 py-1.5 font-manrope text-[12px]"
              >
                Go to Control Room Sign-In
              </button>
            </div>
          ) : (
            <>
              <div className="max-h-56 overflow-y-auto space-y-2">
                {chatHistory.length === 0 ? (
                  <p className="font-manrope text-[12px] text-white/50">
                    Ask about unclaimed criticals, active incidents, or resource readiness.
                  </p>
                ) : (
                  chatHistory.map((c, idx) => (
                    <div key={idx} className="border border-white/15 p-2.5 space-y-1">
                      <div className="font-manrope text-[11px] text-[#AFDDFF]">Q: {c.q}</div>
                      <div className="font-manrope text-[12px] text-white whitespace-pre-wrap">{c.a}</div>
                    </div>
                  ))
                )}
              </div>
              {chatErr && <p className="font-manrope text-[11px] text-red-400">{chatErr}</p>}
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!chatQ.trim()) return;
                  const q = chatQ;
                  setChatQ('');
                  setChatErr('');
                  try {
                    const res = await apiFetch<{ answer: string }>('/command/chat', {
                      method: 'POST',
                      body: JSON.stringify({ question: q }),
                    });
                    setChatHistory((h) => [...h, { q, a: res.answer }]);
                  } catch (err) {
                    setChatErr(err instanceof Error ? err.message : 'Copilot unavailable');
                  }
                }}
                className="flex gap-2"
              >
                <input
                  type="text"
                  value={chatQ}
                  onChange={(e) => setChatQ(e.target.value)}
                  placeholder="Ask Command Copilot..."
                  className="flex-1 bg-black border border-white/25 px-2.5 py-1.5 text-[12px] text-white"
                />
                <button type="submit" className="bg-[#AFDDFF] text-black px-3 py-1.5 text-[12px]">
                  Ask
                </button>
              </form>
            </>
          )}
        </div>
      )}
    </>
  );
}
