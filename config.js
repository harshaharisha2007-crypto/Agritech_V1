/**
 * AgriTech Runtime Configuration
 *
 * Update PRODUCTION_API_URL when you deploy your backend to:
 *  - Hugging Face Spaces: "https://<your-hf-username>-agritech-api.hf.space"
 *  - AWS / Oracle / Cloud: "https://api.yourdomain.com"
 */
(function () {
  const isLocal =
    window.location.hostname === "localhost" ||
    window.location.hostname === "127.0.0.1" ||
    window.location.protocol === "file:";

  const LOCAL_API_URL = "http://localhost:8000";
  const PRODUCTION_API_URL = "https://YOUR-HF-USERNAME-agritech-api.hf.space";

  window.AGRITECH_CONFIG = {
    API_BASE_URL: isLocal ? LOCAL_API_URL : PRODUCTION_API_URL,
  };
})();
