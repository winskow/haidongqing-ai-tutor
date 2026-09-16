import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { AuthProvider } from '@/context/AuthContext';
import { AppErrorBoundary } from '@/components/AppErrorBoundary';
import { colors } from '@/theme';

export default function RootLayout() {
  return (
    <AppErrorBoundary>
      <AuthProvider>
        <StatusBar style="dark" />
        <Stack screenOptions={{ headerShadowVisible: false, headerStyle: { backgroundColor: colors.background }, headerTintColor: colors.text, contentStyle: { backgroundColor: colors.background } }}>
          <Stack.Screen name="index" options={{ headerShown: false }} />
          <Stack.Screen name="auth" options={{ title: '' }} />
          <Stack.Screen name="onboarding" options={{ title: '建立学生档案', headerBackVisible: false }} />
          <Stack.Screen name="home" options={{ headerShown: false }} />
          <Stack.Screen name="account" options={{ title: '账号与双端同步', headerBackTitle: '首页' }} />
          <Stack.Screen name="legal-consent" options={{ title: '协议与隐私', headerBackTitle: '返回' }} />
          <Stack.Screen name="tutor" options={{ title: 'AI Tutor', headerBackTitle: '首页' }} />
          <Stack.Screen name="memory" options={{ title: '学习记忆', headerBackTitle: 'Tutor' }} />
          <Stack.Screen name="exam" options={{ title: '记录一次考试', headerBackTitle: '返回' }} />
          <Stack.Screen name="goal" options={{ title: '设置目标', headerBackTitle: '返回' }} />
          <Stack.Screen name="learning" options={{ title: '目标进度', headerBackTitle: '首页' }} />
          <Stack.Screen name="admissions" options={{ title: '全国31个内地省区市升学信息中心', headerBackTitle: '返回' }} />
        </Stack>
      </AuthProvider>
    </AppErrorBoundary>
  );
}
