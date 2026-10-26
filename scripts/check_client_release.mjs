import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';


const SCRIPT_DIRECTORY = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_ROOT = path.resolve(SCRIPT_DIRECTORY, '..');
const PLACEHOLDER_PATTERN = /(your[-_]|example\.com|replace[-_]|touristappid)/i;

const result = (name, passed, detail) => ({ name, passed: Boolean(passed), detail });

function readJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, 'utf8'));
}

function readEnvFile(filePath) {
  if (!fs.existsSync(filePath)) return {};
  const values = {};
  for (const line of fs.readFileSync(filePath, 'utf8').split(/\r?\n/)) {
    const match = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
    if (!match || match[1].startsWith('#')) continue;
    let value = match[2];
    if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) {
      value = value.slice(1, -1);
    }
    values[match[1]] = value;
  }
  return values;
}

function productionUrl(value) {
  if (!value || PLACEHOLDER_PATTERN.test(value)) return null;
  try {
    const parsed = new URL(value);
    const host = parsed.hostname.toLowerCase();
    const octets = host.split('.').map(Number);
    const privateIpv4 = (
      octets.length === 4
      && octets.every((octet) => Number.isInteger(octet) && octet >= 0 && octet <= 255)
      && (octets[0] === 10 || octets[0] === 127 || octets[0] === 0 || octets[0] === 169
        || (octets[0] === 172 && octets[1] >= 16 && octets[1] <= 31)
        || (octets[0] === 192 && octets[1] === 168))
    );
    const privateHost = host === 'localhost' || host === '[::1]' || host.endsWith('.local') || privateIpv4 || !host.includes('.');
    if (parsed.protocol !== 'https:' || privateHost || parsed.username || parsed.password || parsed.search || parsed.hash) return null;
    if (parsed.pathname !== '/' && parsed.pathname !== '') return null;
    return parsed.origin;
  } catch {
    return null;
  }
}

function isServerSecret(value) {
  if (/service[-_]?role/i.test(value) || /^sb_secret_/i.test(value)) return true;
  const parts = value.split('.');
  if (parts.length !== 3) return false;
  try {
    const payload = JSON.parse(Buffer.from(parts[1], 'base64url').toString('utf8'));
    return payload.role === 'service_role';
  } catch {
    return false;
  }
}

function pngDimensions(filePath) {
  const header = fs.readFileSync(filePath).subarray(0, 24);
  const signature = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  if (header.length < 24 || !header.subarray(0, 8).equals(signature) || header.toString('ascii', 12, 16) !== 'IHDR') {
    throw new Error('not a PNG');
  }
  return { width: header.readUInt32BE(16), height: header.readUInt32BE(20) };
}

function iconCheck(root, relativePath, minimumSize, name) {
  try {
    const dimensions = pngDimensions(path.resolve(root, 'apps/mobile', relativePath));
    const passed = dimensions.width === dimensions.height && dimensions.width >= minimumSize;
    return result(name, passed, passed ? `${dimensions.width}×${dimensions.height} PNG` : `必须是至少 ${minimumSize}×${minimumSize} 的正方形 PNG`);
  } catch {
    return result(name, false, '图标文件缺失或不是有效 PNG');
  }
}

export function checkClientRelease({ root = DEFAULT_ROOT, environment = process.env } = {}) {
  const rootPackage = readJson(path.join(root, 'package.json'));
  const mobilePackage = readJson(path.join(root, 'apps/mobile/package.json'));
  const miniPackage = readJson(path.join(root, 'apps/miniprogram/package.json'));
  const expo = readJson(path.join(root, 'apps/mobile/app.json')).expo;
  const eas = readJson(path.join(root, 'apps/mobile/eas.json'));
  const miniProject = readJson(path.join(root, 'apps/miniprogram/project.config.json'));
  const mobileFileEnvironment = readEnvFile(path.join(root, 'apps/mobile/.env'));
  const miniFileEnvironment = readEnvFile(path.join(root, 'apps/miniprogram/.env'));
  const env = {
    mobileApiUrl: environment.EXPO_PUBLIC_API_URL || mobileFileEnvironment.EXPO_PUBLIC_API_URL || '',
    supabaseUrl: environment.EXPO_PUBLIC_SUPABASE_URL || mobileFileEnvironment.EXPO_PUBLIC_SUPABASE_URL || '',
    supabaseKey: environment.EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY || mobileFileEnvironment.EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY || '',
    miniApiUrl: environment.TARO_APP_API_URL || miniFileEnvironment.TARO_APP_API_URL || '',
  };

  const versions = [rootPackage.version, mobilePackage.version, miniPackage.version, expo.version];
  const mobileApiOrigin = productionUrl(env.mobileApiUrl);
  const miniApiOrigin = productionUrl(env.miniApiUrl);
  const supabaseOrigin = productionUrl(env.supabaseUrl);
  const iosBundle = expo.ios?.bundleIdentifier || '';
  const androidPackage = expo.android?.package || '';
  const publishableKeyReady = (
    env.supabaseKey.length >= 20
    && !PLACEHOLDER_PATTERN.test(env.supabaseKey)
    && !isServerSecret(env.supabaseKey)
  );
  const checks = [
    result('客户端版本一致', new Set(versions).size === 1 && Boolean(versions[0]), `根项目、APP、小程序和 Expo 应统一为 ${versions[0] || '有效版本号'}`),
    result('APP 基础标识', Boolean(expo.name?.trim() && expo.slug?.trim() && expo.scheme?.trim()), '名称、slug 和 URL scheme 均已配置'),
    result('iOS Bundle ID', /^[A-Za-z][A-Za-z0-9-]*(\.[A-Za-z0-9-]+){2,}$/.test(iosBundle) && !/\.example(\.|$)/i.test(iosBundle), '必须是已确认且不可随意变更的反向域名标识'),
    result('Android Package', /^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*){2,}$/.test(androidPackage) && !/\.example(\.|$)/i.test(androidPackage), '必须是已确认且不可随意变更的反向域名标识'),
    result('APP 生产 API', Boolean(mobileApiOrigin), 'EXPO_PUBLIC_API_URL 必须是无凭据、参数和路径的公网 HTTPS 地址'),
    result('APP Supabase URL', Boolean(supabaseOrigin), 'EXPO_PUBLIC_SUPABASE_URL 必须是非占位公网 HTTPS 地址'),
    result('APP Supabase 公钥', publishableKeyReady, '必须提供 Publishable/Anon Key，禁止使用 Service Role Key'),
    result('EAS 生产配置', eas.cli?.appVersionSource === 'remote' && eas.build?.production?.autoIncrement === true, 'production 构建必须使用远端版本并自动递增构建号'),
    result('微信小程序 AppID', /^wx[A-Za-z0-9]{16}$/.test(miniProject.appid || ''), 'project.config.json 必须使用真实 wx AppID，不能保留 touristappid'),
    result('微信发布配置', miniProject.compileType === 'miniprogram' && miniProject.setting?.urlCheck === true && miniProject.setting?.minified === true, '必须启用合法域名检查和代码压缩'),
    result('微信生产 API', Boolean(miniApiOrigin), 'TARO_APP_API_URL 必须是无凭据、参数和路径的公网 HTTPS 地址'),
    result('双端 API 一致', Boolean(mobileApiOrigin && miniApiOrigin && mobileApiOrigin === miniApiOrigin), 'APP 与小程序必须指向同一个生产 API Origin'),
    iconCheck(root, expo.icon || '', 1024, 'APP 商店图标'),
    iconCheck(root, expo.android?.adaptiveIcon?.foregroundImage || '', 432, 'Android 自适应图标'),
  ];
  return checks;
}

function main() {
  let checks;
  try {
    checks = checkClientRelease();
  } catch (error) {
    console.error(`客户端发布检查未开始：${error instanceof Error ? error.message : '配置文件无法读取'}`);
    return 2;
  }
  for (const check of checks) {
    console.log(`${check.passed ? '通过' : '失败'} | ${check.name} | ${check.detail}`);
  }
  const failures = checks.filter((check) => !check.passed);
  console.log(`\n客户端发布检查：${checks.length - failures.length}/${checks.length} 项通过。`);
  return failures.length ? 1 : 0;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main();
}
