import { useEffect, useRef } from "react";

interface Props {
  stream: MediaStream | null;
  color?: string;
  width?: number;
  height?: number;
  bars?: number;
}

/** Live bar visualizer driven by a Web Audio AnalyserNode on the given stream. */
export function Waveform({ stream, color = "#ff6b4a", width = 220, height = 56, bars = 24 }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !stream) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const audio = new AudioContext();
    const src = audio.createMediaStreamSource(stream);
    const analyser = audio.createAnalyser();
    analyser.fftSize = 256;
    analyser.smoothingTimeConstant = 0.75;
    src.connect(analyser);
    const data = new Uint8Array(analyser.frequencyBinCount);

    let raf = 0;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    ctx.scale(dpr, dpr);

    const draw = () => {
      analyser.getByteFrequencyData(data);
      ctx.clearRect(0, 0, width, height);
      const gap = 4;
      const bw = (width - gap * (bars - 1)) / bars;
      const step = Math.floor(data.length / bars / 2); // low-mid frequencies: where voices live
      for (let i = 0; i < bars; i++) {
        let sum = 0;
        for (let j = 0; j < step; j++) sum += data[i * step + j];
        const v = sum / step / 255;
        const h = Math.max(4, v * height);
        const x = i * (bw + gap);
        const y = (height - h) / 2;
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.roundRect(x, y, bw, h, bw / 2);
        ctx.fill();
      }
      raf = requestAnimationFrame(draw);
    };
    draw();

    return () => {
      cancelAnimationFrame(raf);
      src.disconnect();
      audio.close();
    };
  }, [stream, color, width, height, bars]);

  return <canvas ref={canvasRef} style={{ width, height }} />;
}
