// FlClash 脚本覆写模板（配置 -> 脚本 -> 新建并启用）
// 即使更新订阅也不会被覆盖：自动开启 TLS/HTTP Sniffer，并在最顶部拦截 play.googleapis.com
function main(config) {
  config.sniffer = {
    enable: true,
    "override-destination": true,
    "force-dns-mapping": true,
    "parse-pure-ip": true,
    sniff: {
      TLS: { ports: [443, 8443] },
      HTTP: { ports: [80, "8080-8880"], "override-destination": true }
    }
  };
  config.rules = [
    "DOMAIN,play.googleapis.com,REJECT",
    "DOMAIN-SUFFIX,play.googleapis.com,REJECT",
    ...(config.rules || [])
  ];
  return config;
}
