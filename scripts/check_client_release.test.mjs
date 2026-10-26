import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';

import { checkClientRelease } from './check_client_release.mjs';


function writeJson(root, relativePath, value) {
  const filePath = path.join(root, relativePath);
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, JSON.stringify(value));
}

function writePngHeader(root, relativePath, size) {
  const filePath = path.join(root, relativePath);
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const header = Buffer.alloc(24);
  Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]).copy(header, 0);
  header.write('IHDR', 12, 'ascii');
  header.writeUInt32BE(size, 16);
  header.writeUInt32BE(size, 20);
  fs.writeFileSync(filePath, header);
}

function createFixture() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'haidongqing-client-release-'));
  writeJson(root, 'package.json', { version: '0.44.0' });
  writeJson(root, 'apps/mobile/package.json', { version: '0.44.0' });
  writeJson(root, 'apps/miniprogram/package.json', { version: '0.44.0' });
  writeJson(root, 'apps/mobile/app.json', { expo: {
    name: '海冬青 AI Tutor', slug: 'haidongqing-ai-tutor', scheme: 'haidongqing', version: '0.44.0',
    icon: './assets/icon.png', ios: { bundleIdentifier: 'com.haidongqing.aitutor' },
    android: { package: 'com.haidongqing.aitutor', adaptiveIcon: { foregroundImage: './assets/adaptive-icon.png' } },
  } });
  writeJson(root, 'apps/mobile/eas.json', { cli: { appVersionSource: 'remote' }, build: { production: { autoIncrement: true } } });
  writeJson(root, 'apps/miniprogram/project.config.json', {
    appid: 'wx1234567890abcdef', compileType: 'miniprogram', setting: { urlCheck: true, minified: true },
  });
  writePngHeader(root, 'apps/mobile/assets/icon.png', 1024);
  writePngHeader(root, 'apps/mobile/assets/adaptive-icon.png', 432);
  return root;
}

const validEnvironment = {
  EXPO_PUBLIC_API_URL: 'https://api.haidongqing.test',
  EXPO_PUBLIC_SUPABASE_URL: 'https://data.haidongqing.test',
  EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY: 'sb_publishable_safe_client_key',
  TARO_APP_API_URL: 'https://api.haidongqing.test',
};

test('release-ready client configuration passes every check', () => {
  const root = createFixture();
  try {
    const checks = checkClientRelease({ root, environment: validEnvironment });
    assert.equal(checks.length, 14);
    assert.deepEqual(checks.filter((check) => !check.passed), []);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('placeholders, local URLs, mismatched targets and service keys fail without leaking values', () => {
  const root = createFixture();
  const secretPayload = Buffer.from(JSON.stringify({ role: 'service_role' })).toString('base64url');
  const secretValue = `header.${secretPayload}.signature-do-not-print`;
  try {
    writeJson(root, 'apps/miniprogram/project.config.json', {
      appid: 'touristappid', compileType: 'miniprogram', setting: { urlCheck: false, minified: true },
    });
    const checks = checkClientRelease({ root, environment: {
      EXPO_PUBLIC_API_URL: 'http://127.0.0.1:8000',
      EXPO_PUBLIC_SUPABASE_URL: 'https://your-project.supabase.co',
      EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY: secretValue,
      TARO_APP_API_URL: 'https://other-api.haidongqing.test',
    } });
    const failedNames = new Set(checks.filter((check) => !check.passed).map((check) => check.name));
    assert(failedNames.has('APP 生产 API'));
    assert(failedNames.has('APP Supabase URL'));
    assert(failedNames.has('APP Supabase 公钥'));
    assert(failedNames.has('微信小程序 AppID'));
    assert(failedNames.has('微信发布配置'));
    assert(failedNames.has('双端 API 一致'));
    assert.equal(JSON.stringify(checks).includes(secretValue), false);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('private network production URLs and modern Supabase secret keys are rejected', () => {
  const root = createFixture();
  try {
    const checks = checkClientRelease({ root, environment: {
      EXPO_PUBLIC_API_URL: 'https://192.168.1.20',
      EXPO_PUBLIC_SUPABASE_URL: 'https://data.haidongqing.test',
      EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY: 'sb_secret_server_only_key_123456789',
      TARO_APP_API_URL: 'https://api.internal.local',
    } });
    const failedNames = new Set(checks.filter((check) => !check.passed).map((check) => check.name));
    assert(failedNames.has('APP 生产 API'));
    assert(failedNames.has('APP Supabase 公钥'));
    assert(failedNames.has('微信生产 API'));
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});
