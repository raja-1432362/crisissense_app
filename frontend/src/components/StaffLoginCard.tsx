import { Lock } from 'lucide-react';
import { useState } from 'react';
import { apiFetch, setAuth } from '../lib/api';
import { isFirebaseConfigured, signInWithGoogleFirebase } from '../lib/firebase';

interface LoginResponse {
  token?: string;
  role?: string;
  username?: string;
  mfa_required?: boolean;
  challenge_token?: string;
}

export function StaffLoginCard({ onSuccess }: { onSuccess: () => void }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [otp, setOtp] = useState('');
  const [challengeToken, setChallengeToken] = useState<string | null>(null);
  const [error, setError] = useState('');

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      const res = challengeToken
        ? await apiFetch<LoginResponse>('/auth/mfa/verify', {
            method: 'POST',
            body: JSON.stringify({ challenge_token: challengeToken, code: otp }),
          })
        : await apiFetch<LoginResponse>('/auth/login', {
            method: 'POST',
            body: JSON.stringify({ username, password, otp: otp || null }),
          });
      if (res.mfa_required && res.challenge_token) {
        setChallengeToken(res.challenge_token);
        setError('Enter your 6-digit MFA code to finish signing in.');
        return;
      }
      if (res.token && res.role && res.username) {
        setAuth(res.token, res.role, res.username);
        onSuccess();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign-in failed');
    }
  };

  return (
    <form onSubmit={submit} className="max-w-[420px] mx-auto border border-[#AFDDFF]/60 p-6 bg-black">
      <div className="flex items-center gap-2 text-[#AFDDFF] font-manrope text-[13px] mb-4">
        <Lock className="w-4 h-4" />
        <span>[ STAFF_AUTHENTICATION ]</span>
      </div>
      <div className="space-y-4">
        <div>
          <label htmlFor="st-u" className="block font-manrope text-[12px] text-white/70 mb-1">
            Username
          </label>
          <input
            id="st-u"
            type="text"
            required
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className="w-full bg-black border border-white/25 px-3 py-2 font-manrope text-[13px] text-white focus:border-[#AFDDFF] focus:outline-none"
          />
        </div>
        <div>
          <label htmlFor="st-p" className="block font-manrope text-[12px] text-white/70 mb-1">
            Password
          </label>
          <input
            id="st-p"
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full bg-black border border-white/25 px-3 py-2 font-manrope text-[13px] text-white focus:border-[#AFDDFF] focus:outline-none"
          />
        </div>
        <div>
          <label htmlFor="st-o" className="block font-manrope text-[12px] text-white/70 mb-1">
            MFA Code (TOTP / Recovery)
          </label>
          <input
            id="st-o"
            type="text"
            inputMode="numeric"
            value={otp}
            onChange={(e) => setOtp(e.target.value)}
            className="w-full bg-black border border-white/25 px-3 py-2 font-manrope text-[13px] text-white focus:border-[#AFDDFF] focus:outline-none"
          />
        </div>
        {error && <p className="font-manrope text-[12px] text-[#AFDDFF]">{error}</p>}
        <button
          type="submit"
          className="w-full bg-[#AFDDFF] hover:bg-[#c8e8ff] text-black font-manrope text-[13px] uppercase tracking-wide py-2.5 transition-colors"
        >
          {challengeToken ? 'Verify MFA' : 'Sign In'}
        </button>

        <div className="border-t border-white/15 pt-4">
          <button
            type="button"
            onClick={async () => {
              setError('');
              try {
                const { idToken } = await signInWithGoogleFirebase();
                const res = await apiFetch<LoginResponse>('/auth/firebase', {
                  method: 'POST',
                  body: JSON.stringify({ id_token: idToken, mode: 'staff' }),
                });
                if (res.token && res.role && res.username) {
                  setAuth(res.token, res.role, res.username);
                  onSuccess();
                }
              } catch (err) {
                setError(err instanceof Error ? err.message : 'Firebase sign-in failed');
              }
            }}
            className="w-full border border-white/30 bg-white text-black hover:bg-[#AFDDFF] hover:border-[#AFDDFF] font-manrope text-[13px] font-medium py-2.5 px-4 flex items-center justify-center gap-2.5 transition-colors"
          >
            <svg className="w-4 h-4" viewBox="0 0 24 24" aria-hidden="true">
              <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
              <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
              <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
              <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
            </svg>
            Sign in with Google
          </button>
          {!isFirebaseConfigured() && (
            <p className="font-manrope text-[11px] text-white/40 mt-2">
              Configure VITE_FIREBASE_* and FIREBASE_PROJECT_ID to enable Google Sign-In.
            </p>
          )}
        </div>
      </div>
    </form>
  );
}
