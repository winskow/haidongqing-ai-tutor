import { ActivityIndicator, Pressable, StyleSheet, Text, type PressableProps } from 'react-native';
import { colors, radius } from '@/theme';

export function Button({ title, loading, variant = 'primary', ...props }: PressableProps & { title: string; loading?: boolean; variant?: 'primary' | 'secondary' | 'ghost' | 'danger' }) {
  return (
    <Pressable {...props} disabled={props.disabled || loading} style={({ pressed }) => [styles.base, styles[variant], pressed && styles.pressed, (props.disabled || loading) && styles.disabled]}>
      {loading ? <ActivityIndicator color={variant === 'primary' ? colors.white : variant === 'danger' ? colors.danger : colors.primary} /> : <Text style={[styles.text, variant !== 'primary' && styles.darkText, variant === 'danger' && styles.dangerText]}>{title}</Text>}
    </Pressable>
  );
}
const styles = StyleSheet.create({
  base: { minHeight: 54, borderRadius: radius.md, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 20 },
  primary: { backgroundColor: colors.primary }, secondary: { backgroundColor: colors.primarySoft }, ghost: { backgroundColor: 'transparent' }, danger: { backgroundColor: '#FFF0EE' },
  text: { color: colors.white, fontSize: 16, fontWeight: '700' }, darkText: { color: colors.primary }, dangerText: { color: colors.danger }, pressed: { opacity: 0.84 }, disabled: { opacity: 0.55 },
});
