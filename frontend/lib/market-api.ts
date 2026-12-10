// Production wiring for the market client: the shared HTTP transport from lib/api.ts.
// Tests use lib/market-client.ts directly with a fake transport.

import { requestJson } from "./api";
import { createMarketClient } from "./market-client";

export const marketApi = createMarketClient({
  get: (path) => requestJson(path),
  post: (path, body) => requestJson(path, { method: "POST", body }),
});
