import { Component, type ErrorInfo, type PropsWithChildren, type ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, radius } from '@/theme';

interface State {
  error: Error | null;
}

export class AppErrorBoundary extends Component<PropsWithChildren, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Unhandled mobile render error', error, info.componentStack);
  }

  private retry = () => this.setState({ error: null });

  render(): ReactNode {
    if (!this.state.error) return this.props.children;
    return <View accessibilityRole="alert" style={styles.page}>
      <View style={styles.mark}><Text style={styles.markText}>!</Text></View>
      <Text style={styles.title}>页面暂时无法显示</Text>
      <Text style={styles.copy}>应用已停止当前页面，避免继续产生错误。你的云端学习档案不会因此丢失，可以先尝试重新加载。</Text>
      {__DEV__ ? <Text selectable style={styles.debug}>{this.state.error.message}</Text> : null}
      <Pressable accessibilityRole="button" onPress={this.retry} style={styles.button}>
        <Text style={styles.buttonText}>重新加载页面</Text>
      </Pressable>
    </View>;
  }
}

const styles = StyleSheet.create({
  page: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 32, backgroundColor: colors.background },
  mark: { width: 58, height: 58, alignItems: 'center', justifyContent: 'center', borderRadius: 20, backgroundColor: '#FFF0EE' },
  markText: { color: colors.danger, fontSize: 30, fontWeight: '900' },
  title: { color: colors.text, fontSize: 23, fontWeight: '800', marginTop: 20 },
  copy: { maxWidth: 360, color: colors.textMuted, fontSize: 14, lineHeight: 22, textAlign: 'center', marginTop: 10 },
  debug: { maxWidth: 360, color: colors.danger, fontSize: 11, lineHeight: 17, marginTop: 16 },
  button: { minWidth: 190, alignItems: 'center', borderRadius: radius.md, backgroundColor: colors.primary, paddingHorizontal: 22, paddingVertical: 14, marginTop: 24 },
  buttonText: { color: colors.white, fontWeight: '800' },
});
