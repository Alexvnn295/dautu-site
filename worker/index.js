// Worker "dautu": phục vụ website tĩnh (build/site) và tự dựng lại theo lịch.
//
// Lịch (wrangler.jsonc > triggers.crons) gọi Deploy Hook của Workers Builds → Cloudflare dựng lại từ nhánh main;
// bước dựng (tools/cloudflare_build.sh) lấy số liệu cuối ngày thẳng từ API công khai rồi mới tạo trang.
// DEPLOY_HOOK_URL là secret (Settings > Variables and secrets), không nằm trong repo.
// Trong phiên, trang đang mở hỏi /api/live mỗi phút (worker/live.js) nên không cần dựng lại để có giá mới.
import { handleLive } from "./live.js";

export default {
  async fetch(request, env, ctx) {
    if (new URL(request.url).pathname === "/api/live") return handleLive(request, env, ctx);
    return env.ASSETS.fetch(request);
  },

  async scheduled(event, env, ctx) {
    if (!env.DEPLOY_HOOK_URL) {
      console.log("Chưa đặt DEPLOY_HOOK_URL: bỏ qua lần dựng theo lịch");
      return;
    }
    ctx.waitUntil(
      fetch(env.DEPLOY_HOOK_URL, { method: "POST" }).then(async (r) => {
        console.log(`Deploy Hook (${event.cron}) → HTTP ${r.status}`);
      }),
    );
  },
};
