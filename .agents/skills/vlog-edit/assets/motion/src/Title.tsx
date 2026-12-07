import '@fontsource/noto-serif-sc/400.css';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';

export const defaults = {
  sequence: {width: 1920, height: 1080, fps: [25, 1]},
  graphic: {kind: 'intro', text: '入夜', style: '暖白细字，随街灯逐字亮起', len_f: 50},
};

const ramp = (x: number) => Math.max(0, Math.min(1, x));

export function Title({graphic}: typeof defaults) {
  const t = useCurrentFrame();
  const {durationInFrames: n, width, height} = useVideoConfig();
  const chars = Array.from(graphic.text);
  const lower = graphic.kind === 'lower-third';
  const size = Math.min(height * (lower ? 0.062 : 0.12), width * 0.78 / Math.max(1, chars.length));
  const exit = ramp((n - t) / Math.max(1, n * 0.16));
  return <AbsoluteFill style={{
    alignItems: lower ? 'flex-start' : 'center', justifyContent: lower ? 'flex-end' : 'center',
    padding: lower ? height * 0.09 : 0, opacity: exit, color: '#fff3dc',
    fontFamily: '"Noto Serif SC", serif', textShadow: '0 2px 12px rgba(20,12,4,.55)',
  }}>
    <div style={{fontSize: size, letterSpacing: '0.12em', lineHeight: 1.4}}>
      {chars.map((char, i) => {
        const progress = ramp((t / n - 0.20 * i / Math.max(1, chars.length - 1)) / 0.23);
        return <span key={i} style={{display: 'inline-block', opacity: progress,
          transform: 'translateY(' + interpolate(progress, [0, 1], [size * .16, 0]) + 'px)'}}>
          {char}
        </span>;
      })}
    </div>
    <div style={{height: Math.max(1, height / 540), width: size * 0.85 * ramp(t / (n * .38)),
      backgroundColor: '#e7bc78', marginTop: height * 0.013}} />
  </AbsoluteFill>;
}
