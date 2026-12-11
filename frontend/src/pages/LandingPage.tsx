import { useNavigate } from 'react-router-dom';
import { GridLines } from '../components/GridLines';
import { TopNav } from '../components/TopNav';

function ConnectorLine({
  x1,
  y1,
  x2,
  y2,
  delay,
}: {
  x1: string;
  y1: string;
  x2: string;
  y2: string;
  delay: number;
}) {
  return (
    <svg
      className="absolute inset-0 w-full h-full pointer-events-none anim-fade-in"
      style={{ animationDelay: `${delay}ms` }}
    >
      <line
        x1={x1}
        y1={y1}
        x2={x2}
        y2={y2}
        stroke="rgba(255,255,255,0.25)"
        strokeWidth="1"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

function CentralNodes() {
  return (
    <div className="absolute inset-0 pointer-events-none hidden md:block">
      {/* Node 1: VOICE_&_TEXT_INTAKE */}
      <div className="absolute top-[11%] left-[26%] anim-slide-left" style={{ animationDelay: '1100ms' }}>
        <span className="font-manrope text-white text-[13px] leading-[15.6px] whitespace-nowrap">
          [ VOICE_&amp;_TEXT_INTAKE ]
        </span>
        <p className="font-manrope text-white/50 text-[11px] leading-[14px] mt-[4px] max-w-[160px]">
          Multilingual offline-first capture in Bengali, Hindi, Banglish &amp; English.
        </p>
      </div>
      <ConnectorLine x1="38%" y1="14%" x2="52%" y2="14%" delay={1200} />
      <ConnectorLine x1="52%" y1="14%" x2="60%" y2="27%" delay={1400} />
      <div
        className="absolute top-[27%] left-[60%] w-[80px] h-[80px] lg:w-[100px] lg:h-[100px] border border-white/80 anim-scale-in"
        style={{ animationDelay: '1500ms' }}
      />

      {/* Node 2: GROUNDED_LOCATION */}
      <div className="absolute top-[76%] left-[3%] anim-slide-left" style={{ animationDelay: '1400ms' }}>
        <span className="font-manrope text-white text-[13px] leading-[15.6px] whitespace-nowrap">
          [ GROUNDED_LOCATION ]
        </span>
        <p className="font-manrope text-white/50 text-[11px] leading-[14px] mt-[4px] max-w-[160px]">
          Gazetteer-verified areas and separated reporter vs. incident coordinates.
        </p>
      </div>
      <ConnectorLine x1="32%" y1="58%" x2="20%" y2="74%" delay={1500} />
      <ConnectorLine x1="20%" y1="74%" x2="6%" y2="74%" delay={1700} />
      <div
        className="absolute top-[58%] left-[32%] w-[80px] h-[80px] lg:w-[100px] lg:h-[100px] border border-white/80 anim-scale-in"
        style={{ animationDelay: '1800ms' }}
      />

      {/* Node 3: FOUR_EYES_TRIAGE */}
      <div className="absolute top-[50%] left-[78%] anim-slide-right" style={{ animationDelay: '1700ms' }}>
        <span className="font-manrope text-white text-[13px] leading-[15.6px] whitespace-nowrap">
          [ FOUR_EYES_TRIAGE ]
        </span>
        <p className="font-manrope text-white/50 text-[11px] leading-[14px] mt-[4px] max-w-[180px]">
          Deterministic safety rules, claim-level verification &amp; human oversight.
        </p>
      </div>
      <ConnectorLine x1="78%" y1="53%" x2="63%" y2="53%" delay={1800} />
      <ConnectorLine x1="63%" y1="53%" x2="50%" y2="63%" delay={2000} />
      <div
        className="absolute top-[63%] left-[50%] w-[80px] h-[80px] lg:w-[100px] lg:h-[100px] border border-white/80 anim-scale-in"
        style={{ animationDelay: '2100ms' }}
      />
    </div>
  );
}

export default function LandingPage() {
  const navigate = useNavigate();

  return (
    <section className="relative w-full h-screen overflow-hidden bg-black">
      <video
        className="absolute inset-0 w-full h-full object-cover anim-fade-in"
        src="https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260813_115057_94c3699b-0fd1-4124-bcf3-3626bb8c1f77.mp4"
        autoPlay
        muted
        loop
        playsInline
      />

      <div className="relative z-10 w-full h-full">
        <TopNav absolute />

        <h1
          className="font-graphik text-white font-normal leading-[1em] absolute anim-fade-up text-[32px] sm:text-[48px] md:text-[68px] top-[140px] sm:top-[160px] md:top-[178px] left-5 md:left-[35px] max-w-[300px] sm:max-w-[420px] md:max-w-[554px]"
          style={{ animationDelay: '400ms' }}
        >
          Rapid Triage. Verified Relief.
        </h1>

        <GridLines />
        <CentralNodes />

        <div className="absolute bottom-5 md:bottom-[35px] left-5 md:left-[35px] right-5 md:right-[35px] flex flex-col md:flex-row items-start md:items-end justify-between gap-5 md:gap-0">
          <button
            type="button"
            onClick={() => navigate('/report')}
            className="bg-[#AFDDFF] px-[16px] md:px-[20px] py-[10px] md:py-[12px] flex items-center gap-[10px] hover:bg-[#c8e8ff] transition-colors anim-fade-up"
            style={{ animationDelay: '900ms' }}
          >
            <span className="text-black text-[16px] leading-none">&#10022;</span>
            <span className="font-manrope text-black text-[12px] md:text-[13px] leading-[15.6px] uppercase tracking-wide">
              Report an Emergency
            </span>
          </button>

          <div
            className="relative max-w-[280px] hidden sm:block anim-slide-right"
            style={{ animationDelay: '1100ms' }}
          >
            <span className="font-manrope text-black text-[13px] leading-[15.6px] bg-[#AFDDFF] px-[6px] py-[2px] inline-block mb-[10px]">
              NOT A HOTLINE — AN INTELLIGENCE AID
            </span>

            <div className="relative p-[20px]">
              <svg
                className="absolute inset-0 w-full h-full pointer-events-none"
                viewBox="0 0 280 168"
                preserveAspectRatio="none"
              >
                <polygon
                  points="0.5,0.5 279.5,0.5 279.5,167.5 30,167.5 0.5,137.5"
                  fill="none"
                  stroke="#AFDDFF"
                  strokeWidth="1"
                  vectorEffect="non-scaling-stroke"
                />
              </svg>
              <p className="relative font-manrope text-white text-[13px] leading-[18px] mb-[18px]">
                Converts incomplete multilingual disaster reports into grounded, evidence-backed incident records for human-operated control rooms.
              </p>
              <button
                type="button"
                onClick={() => navigate('/control')}
                className="relative font-manrope text-[#AFDDFF] text-[13px] leading-[15.6px] cursor-pointer hover:underline"
              >
                OPEN_CONTROL_ROOM
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
