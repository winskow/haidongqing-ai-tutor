import { useState } from 'react';
import { Alert, StyleSheet, Text, View } from 'react-native';
import { router } from 'expo-router';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { Field } from '@/components/Field';
import { useAuth } from '@/context/AuthContext';
import { colors, radius } from '@/theme';

export default function AuthScreen() {
  const { signIn, signUp, isDemoMode } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('demo@haidongqing.ai');
  const [password, setPassword] = useState('Demo123456');
  const [loading, setLoading] = useState(false);

  const submit = async () => {
    if (!/^\S+@\S+\.\S+$/.test(email)) return Alert.alert('请填写有效邮箱');
    if (password.length < 6) return Alert.alert('密码至少需要 6 位');
    setLoading(true);
    try {
      if (mode === 'login') await signIn(email.trim(), password);
      else await signUp(email.trim(), password);
      router.replace('/');
    } catch (error) {
      const message = error instanceof Error ? error.message : '请稍后重试';
      Alert.alert(message.startsWith('注册成功') ? '请检查邮箱' : mode === 'login' ? '登录失败' : '注册失败', message);
    }
    finally { setLoading(false); }
  };

  return <Screen><View style={styles.header}><Text style={styles.title}>{mode === 'login' ? '欢迎回来' : '创建你的 Tutor'}</Text><Text style={styles.subtitle}>{mode === 'login' ? '继续你的专属学习旅程' : '先从一个简单的账号开始'}</Text></View>{isDemoMode && <View style={styles.demo}><Text style={styles.demoTitle}>本地演示模式</Text><Text style={styles.demoText}>未配置 Supabase，任意合规邮箱和 6 位密码均可进入，数据会保存在本机。</Text></View>}<Field label="邮箱" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" /><Field label="密码" value={password} onChangeText={setPassword} secureTextEntry autoComplete={mode === 'login' ? 'current-password' : 'new-password'} /><Button title={mode === 'login' ? '登录' : '注册'} loading={loading} onPress={submit} /><Button variant="ghost" title={mode === 'login' ? '还没有账号？立即注册' : '已有账号？返回登录'} onPress={() => setMode(mode === 'login' ? 'register' : 'login')} /><Button variant="ghost" title="查看用户协议与隐私政策" onPress={() => router.push('/legal-consent')} /></Screen>;
}
const styles = StyleSheet.create({ header: { marginTop: 22, marginBottom: 32 }, title: { fontSize: 32, fontWeight: '800', color: colors.text }, subtitle: { marginTop: 10, color: colors.textMuted, fontSize: 16 }, demo: { borderRadius: radius.md, backgroundColor: colors.primarySoft, padding: 16, marginBottom: 24 }, demoTitle: { color: colors.primary, fontWeight: '700', marginBottom: 5 }, demoText: { color: colors.textMuted, fontSize: 13, lineHeight: 20 } });
