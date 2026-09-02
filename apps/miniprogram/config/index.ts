import { defineConfig, type UserConfigExport } from '@tarojs/cli';
import path from 'node:path';

const config: UserConfigExport = {
  projectName: 'haidongqing-miniprogram',
  date: '2026-8-26',
  designWidth: 750,
  deviceRatio: { 750: 1 },
  sourceRoot: 'src',
  outputRoot: 'dist',
  framework: 'react',
  compiler: 'webpack5',
  alias: { '@': path.resolve(__dirname, '..', 'src') },
  cache: { enable: true },
  defineConstants: {
    API_BASE_URL: JSON.stringify(process.env.TARO_APP_API_URL || 'http://127.0.0.1:8000'),
  },
  mini: {
    postcss: {
      pxtransform: { enable: true, config: {} },
      url: { enable: true, config: { limit: 1024 } },
      cssModules: { enable: false },
    },
    webpackChain(chain) {
      // Taro enables one minifier worker per CPU by default. On developer
      // machines with limited memory this can terminate an otherwise valid
      // production build, so keep both minifiers in the main process.
      for (const name of ['terserPlugin', 'cssoWebpackPlugin']) {
        chain.optimization.minimizer(name).tap((args) => [
          { ...args[0], parallel: false },
        ]);
      }
    },
  },
};

export default defineConfig(config);
