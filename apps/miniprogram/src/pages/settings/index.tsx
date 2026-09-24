import { Button, Text, View } from '@tarojs/components';
import Taro from '@tarojs/taro';
import { useState } from 'react';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

const openDocument = (document: 'privacy' | 'terms' | 'minors') => {
  void Taro.navigateTo({ url: `/pages/legal/index?document=${document}` });
};

export default function SettingsPage() {
  const [deleting, setDeleting] = useState(false);

  const logout = () => {
    session.clear();
    void Taro.switchTab({ url: '/pages/home/index' });
  };

  const deleteAccount = async () => {
    const first = await Taro.showModal({
      title: '注销账号',
      content: '注销后，学生档案、考试成绩、学习目标、任务、聊天记录、长期记忆和会员使用记录都会永久删除，无法恢复。',
      confirmText: '继续',
      confirmColor: '#b42318',
    });
    if (!first.confirm) return;
    const second = await Taro.showModal({
      title: '最后确认',
      content: '你确定要永久注销当前账号吗？共享的官方升学数据不会受到影响。',
      confirmText: '确认注销',
      confirmColor: '#b42318',
    });
    if (!second.confirm) return;
    const token = session.getToken();
    if (!token) return logout();
    setDeleting(true);
    try {
      await api.deleteAccount(token);
      session.clear();
      await Taro.showToast({ title: '账号已注销', icon: 'success' });
      setTimeout(() => void Taro.switchTab({ url: '/pages/home/index' }), 600);
    } catch (reason) {
      await Taro.showModal({
        title: '注销失败',
        content: reason instanceof Error ? reason.message : '请稍后重试',
        showCancel: false,
      });
    } finally {
      setDeleting(false);
    }
  };

  return <View className='page'>
    <Text className='eyebrow'>账户与安全</Text>
    <Text className='title'>设置</Text>

    <View className='notice'>
      <Text className='noticeTitle'>未成年人使用提示</Text>
      <Text className='noticeText'>建议在监护人知情和指导下使用。不要在聊天中发送身份证号、家庭住址、联系方式、准考证照片等敏感信息。AI 内容仅供学习辅助，升学政策以教育考试部门和院校官方发布为准。</Text>
      <Text className='link' onClick={() => openDocument('minors')}>查看完整提示</Text>
    </View>

    <View className='card'>
      <Text className='item' onClick={() => openDocument('privacy')}>隐私政策<Text className='arrow'>›</Text></Text>
      <Text className='item' onClick={() => openDocument('terms')}>用户协议<Text className='arrow'>›</Text></Text>
      <Text className='item last' onClick={() => openDocument('minors')}>未成年人保护提示<Text className='arrow'>›</Text></Text>
    </View>

    <Button className='secondary' onClick={logout}>退出登录</Button>
    <Button className='danger' loading={deleting} disabled={deleting} onClick={deleteAccount}>永久注销账号</Button>
    <Text className='deleteHint'>注销请求会立即删除产品账户及其关联学习数据。正式发布前请在微信公众平台同步配置“小程序用户隐私保护指引”。</Text>
  </View>;
}
