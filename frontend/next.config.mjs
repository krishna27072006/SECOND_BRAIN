export default {
  // Keep the proxy open beyond the API's 45-second generation timeout.
  experimental: { proxyTimeout: 60000 },
  devIndicators: false,
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination:
          (process.env.API_ORIGIN || "http://127.0.0.1:8000") +
          "/api/v1/:path*",
      },
    ];
  },
};
