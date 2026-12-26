// Local-only inference. Return interaction cues, never images or a biometric template.
self.exports = {};
importScripts("./vision/bundle.js");

(() => {
  let engine;
  let mode;
  async function boot(kind) {
    const path = new URL("./vision", self.location.href).href;
    const files = await self.exports.FilesetResolver.forVisionTasks(path);
    const options = {
      baseOptions: { modelAssetPath: path + "/" + kind + "_landmarker.task", delegate: "CPU" },
      runningMode: "VIDEO",
    };
    if (kind === "face") {
      engine = await self.exports.FaceLandmarker.createFromOptions(files, {
        ...options,
        numFaces: 2,
        outputFaceBlendshapes: true,
        outputFacialTransformationMatrixes: true,
      });
    } else {
      engine = await self.exports.HandLandmarker.createFromOptions(files, { ...options, numHands: 2 });
    }
    mode = kind;
    self.postMessage({ ready: true });
  }
  function face(result) {
    if (result.faceLandmarks.length !== 1) return { count: result.faceLandmarks.length };
    const weights = result.faceBlendshapes[0].categories;
    const smile =
      weights
        .filter((x) => x.categoryName === "mouthSmileLeft" || x.categoryName === "mouthSmileRight")
        .reduce((sum, c) => sum + c.score, 0) / 2;
    const matrix = result.facialTransformationMatrixes[0].data;
    return {
      count: 1,
      smile,
      yaw: -Math.atan2(matrix[8], matrix[10]),
      tilt: Math.asin(Math.max(-1, Math.min(1, matrix[9]))),
    };
  }
  function hand(result) {
    if (result.landmarks.length !== 1) return { count: result.landmarks.length };
    const p = result.landmarks[0];
    // The palm base is steadier than the tip of a bent index finger.
    return { count: 1, x: 1 - p[8].x, y: p[8].y, palm: 1 - p[9].x, palmY: p[9].y };
  }
  self.onmessage = async (event) => {
    const { kind, frame, at } = event.data;
    try {
      if (kind === "face" || kind === "hand") return await boot(kind);
      const result = engine.detectForVideo(frame, at);
      self.postMessage(mode === "face" ? face(result) : hand(result));
    } catch {
      self.postMessage({ failed: true });
    } finally {
      frame?.close();
    }
  };
})();
