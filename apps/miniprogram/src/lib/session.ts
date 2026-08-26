import Taro from '@tarojs/taro';

const TOKEN_KEY = 'hdq_access_token';

export const session = {
  getToken: () => Taro.getStorageSync<string>(TOKEN_KEY) || '',
  setToken: (token: string) => Taro.setStorageSync(TOKEN_KEY, token),
  clear: () => Taro.removeStorageSync(TOKEN_KEY),
};
