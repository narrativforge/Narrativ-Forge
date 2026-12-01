export interface StoryboardMotionFrame {
  scene_number: number;
  caption: string;
  visual_prompt: string;
  motion_effect: string;
  duration_seconds: number;
  image_url: string;
}

const ASPECT_DIMENSIONS: Record<"9:16" | "16:9" | "1:1", { width: number; height: number }> = {
  "9:16": { width: 540, height: 960 },
  "16:9": { width: 960, height: 540 },
  "1:1": { width: 640, height: 640 },
};

async function loadImageBitmapSafe(url: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    const timer = window.setTimeout(() => resolve(null), 9000);
    img.onload = () => {
      window.clearTimeout(timer);
      resolve(img);
    };
    img.onerror = () => {
      window.clearTimeout(timer);
      resolve(null);
    };
    img.src = url;
  });
}

function drawCoverWithMotion(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  width: number,
  height: number,
  progress: number,
  effect: string,
) {
  const imgRatio = img.naturalWidth / Math.max(1, img.naturalHeight);
  const canvasRatio = width / height;
  let drawW = width;
  let drawH = height;
  if (imgRatio > canvasRatio) {
    drawH = height;
    drawW = height * imgRatio;
  } else {
    drawW = width;
    drawH = width / imgRatio;
  }

  let scale = 1.08;
  let offsetX = 0;
  let offsetY = 0;

  if (effect === "zoom_out") {
    scale = 1.2 - 0.14 * progress;
  } else if (effect === "pan_left") {
    scale = 1.15;
    offsetX = (0.5 - progress) * 48;
  } else if (effect === "pan_right") {
    scale = 1.15;
    offsetX = (progress - 0.5) * 48;
  } else {
    scale = 1.04 + 0.16 * progress;
  }

  const finalW = drawW * scale;
  const finalH = drawH * scale;
  const x = (width - finalW) / 2 + offsetX;
  const y = (height - finalH) / 2 + offsetY;
  ctx.drawImage(img, x, y, finalW, finalH);
}

function drawProceduralBackdrop(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  progress: number,
  sceneIndex: number,
) {
  const palettes = [
    ["#0f172a", "#1e3a8a", "#06b6d4"],
    ["#1e1b4b", "#581c87", "#ec4899"],
    ["#090d16", "#064e3b", "#10b981"],
  ];
  const [c1, c2, c3] = palettes[sceneIndex % palettes.length];
  const grad = ctx.createLinearGradient(0, 0, width, height);
  grad.addColorStop(0, c1);
  grad.addColorStop(0.55, c2);
  grad.addColorStop(1, "#020617");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, width, height);

  const cx = width * (0.3 + 0.4 * progress);
  const cy = height * (0.38 - 0.12 * Math.sin(progress * Math.PI));
  const glow = ctx.createRadialGradient(cx, cy, 12, cx, cy, Math.max(width, height) * 0.55);
  glow.addColorStop(0, `${c3}66`);
  glow.addColorStop(1, "transparent");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, width, height);
}

/**
 * Renders AI storyboard keyframes with Ken Burns camera motion into a playable browser WebM clip.
 * Falls back cleanly to a procedural cinematic gradient if remote image CORS or network fails.
 */
export async function renderMotionStoryboardToWebm(
  frames: StoryboardMotionFrame[],
  aspectRatio: "9:16" | "16:9" | "1:1" = "9:16",
): Promise<{ videoUrl: string; width: number; height: number; durationSeconds: number }> {
  const dims = ASPECT_DIMENSIONS[aspectRatio] || ASPECT_DIMENSIONS["9:16"];
  const safeFrames = frames.length > 0 ? frames : [
    {
      scene_number: 1,
      caption: "AI Keyframe Storyboard",
      visual_prompt: "Cinematic scene",
      motion_effect: "zoom_in",
      duration_seconds: 3.0,
      image_url: "",
    },
  ];

  const loadedImages = await Promise.all(
    safeFrames.map((f) => (f.image_url ? loadImageBitmapSafe(f.image_url) : Promise.resolve(null))),
  );

  const canvas = document.createElement("canvas");
  canvas.width = dims.width;
  canvas.height = dims.height;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("Canvas 2D context is not available in this browser.");
  }

  if (typeof MediaRecorder === "undefined" || typeof canvas.captureStream !== "function") {
    throw new Error("Browser MediaRecorder is unavailable; use keyframe storyboard previews below.");
  }

  const mimeType =
    MediaRecorder.isTypeSupported("video/webm;codecs=vp9")
      ? "video/webm;codecs=vp9"
      : MediaRecorder.isTypeSupported("video/webm")
        ? "video/webm"
        : "";

  const stream = canvas.captureStream(24);
  const recorder = mimeType
    ? new MediaRecorder(stream, { mimeType, videoBitsPerSecond: 1_500_000 })
    : new MediaRecorder(stream);

  const chunks: BlobPart[] = [];
  recorder.ondataavailable = (ev) => {
    if (ev.data && ev.data.size > 0) chunks.push(ev.data);
  };

  const totalDuration = safeFrames.reduce((sum, f) => sum + Math.max(1.2, Number(f.duration_seconds) || 2.0), 0);

  const recorded = await new Promise<Blob>((resolve, reject) => {
    recorder.onerror = () => reject(new Error("WebM recording failed on browser canvas."));
    recorder.onstop = () => resolve(new Blob(chunks, { type: mimeType || "video/webm" }));
    recorder.start(100);

    const fps = 24;
    const frameIntervalMs = 1000 / fps;
    let frameIndex = 0;
    let elapsedInScene = 0;

    const tick = () => {
      if (frameIndex >= safeFrames.length) {
        recorder.stop();
        return;
      }

      const scene = safeFrames[frameIndex];
      const sceneDur = Math.max(1.2, Number(scene.duration_seconds) || 2.0);
      const progress = Math.min(1, elapsedInScene / sceneDur);
      const img = loadedImages[frameIndex];

      ctx.clearRect(0, 0, dims.width, dims.height);
      if (img) {
        try {
          drawCoverWithMotion(ctx, img, dims.width, dims.height, progress, scene.motion_effect);
        } catch {
          drawProceduralBackdrop(ctx, dims.width, dims.height, progress, frameIndex);
        }
      } else {
        drawProceduralBackdrop(ctx, dims.width, dims.height, progress, frameIndex);
      }

      // Cinematic vignette + caption overlay
      const bottomGrad = ctx.createLinearGradient(0, dims.height * 0.62, 0, dims.height);
      bottomGrad.addColorStop(0, "rgba(2, 6, 23, 0)");
      bottomGrad.addColorStop(1, "rgba(2, 6, 23, 0.88)");
      ctx.fillStyle = bottomGrad;
      ctx.fillRect(0, dims.height * 0.62, dims.width, dims.height * 0.38);

      ctx.fillStyle = "#38bdf8";
      ctx.font = "bold 14px sans-serif";
      ctx.fillText(`SCENE ${scene.scene_number} • ${scene.motion_effect.toUpperCase()}`, 22, dims.height - 72);

      ctx.fillStyle = "#f8fafc";
      ctx.font = "600 20px sans-serif";
      ctx.fillText(scene.caption.slice(0, 44), 22, dims.height - 40);

      elapsedInScene += frameIntervalMs / 1000;
      if (elapsedInScene >= sceneDur) {
        frameIndex += 1;
        elapsedInScene = 0;
      }
      window.setTimeout(tick, frameIntervalMs);
    };

    tick();
  });

  const videoUrl = URL.createObjectURL(recorded);
  return {
    videoUrl,
    width: dims.width,
    height: dims.height,
    durationSeconds: Number(totalDuration.toFixed(1)),
  };
}
