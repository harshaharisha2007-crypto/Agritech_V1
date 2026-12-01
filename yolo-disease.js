/**
 * AgriTech Leaf Image Preprocessor & Diagnostics Helper
 * Compresses large camera/gallery photos on-device before uploading to /analyze-leaf
 * so rural mobile networks upload quickly without changing the UI.
 */
(function () {
  window.AgriTechDiseaseHelper = {
    /**
     * Resize and compress an image Blob/File to JPEG (max dimension 1024px).
     * Falls back to original blob if browser canvas processing fails.
     */
    async compressImage(blob, maxDimension = 1024, quality = 0.85) {
      if (!blob || !blob.type || !blob.type.startsWith("image/")) {
        return blob;
      }

      return new Promise((resolve) => {
        const img = new Image();
        const objectUrl = URL.createObjectURL(blob);

        img.onload = () => {
          URL.revokeObjectURL(objectUrl);
          let { width, height } = img;

          if (width <= maxDimension && height <= maxDimension && blob.size < 450 * 1024) {
            resolve(blob);
            return;
          }

          if (width > height && width > maxDimension) {
            height = Math.round((height * maxDimension) / width);
            width = maxDimension;
          } else if (height > maxDimension) {
            width = Math.round((width * maxDimension) / height);
            height = maxDimension;
          }

          const canvas = document.createElement("canvas");
          canvas.width = width;
          canvas.height = height;
          const ctx = canvas.getContext("2d");
          if (!ctx) {
            resolve(blob);
            return;
          }
          ctx.drawImage(img, 0, 0, width, height);
          canvas.toBlob(
            (compressed) => resolve(compressed || blob),
            "image/jpeg",
            quality
          );
        };

        img.onerror = () => {
          URL.revokeObjectURL(objectUrl);
          resolve(blob);
        };

        img.src = objectUrl;
      });
    },
  };
})();
