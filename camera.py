import cv2
import threading
import time


class Camera:
    """Thread-safe USB camera manager with MJPEG streaming support."""

    def __init__(self, device_index=0):
        self._device_index = device_index
        self._cap = None
        self._lock = threading.Lock()
        self._frame = None
        self._running = False
        self._thread = None
        self._open_camera()

    def _open_camera(self):
        """Open the camera device."""
        self._cap = cv2.VideoCapture(self._device_index)
        if not self._cap.isOpened():
            raise RuntimeError(f"Cannot open camera at index {self._device_index}")
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    def start(self):
        """Start the background frame-reading thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()

    def _read_loop(self):
        """Continuously read frames from the camera."""
        while self._running:
            ret, frame = self._cap.read()
            if ret:
                with self._lock:
                    self._frame = frame
            else:
                # Attempt reconnection
                time.sleep(1)
                try:
                    self._cap.release()
                    self._open_camera()
                except Exception:
                    pass
            time.sleep(0.03)  # ~30 FPS cap

    def get_frame(self):
        """Return the latest frame as JPEG bytes, or None if unavailable."""
        with self._lock:
            if self._frame is None:
                return None
            _, jpeg = cv2.imencode(".jpg", self._frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            return jpeg.tobytes()

    def capture_image(self):
        """Return a high-quality JPEG capture for analysis/upload."""
        with self._lock:
            if self._frame is None:
                return None
            _, jpeg = cv2.imencode(".jpg", self._frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
            return jpeg.tobytes()

    def generate_mjpeg(self):
        """Generator that yields MJPEG frames for Flask streaming response."""
        while True:
            frame_bytes = self.get_frame()
            if frame_bytes is not None:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
                )
            time.sleep(0.05)  # ~20 FPS for streaming

    def stop(self):
        """Stop the camera and release resources."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._cap:
            self._cap.release()
