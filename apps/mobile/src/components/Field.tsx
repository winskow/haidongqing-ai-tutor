import { StyleSheet, Text, TextInput, View, type TextInputProps } from 'react-native';
import { colors, radius } from '@/theme';

export function Field({ label, optional, ...props }: TextInputProps & { label: string; optional?: boolean }) {
  return <View style={styles.wrap}><Text style={styles.label}>{label}{optional && <Text style={styles.optional}>（选填）</Text>}</Text><TextInput {...props} placeholderTextColor="#9AA49E" style={[styles.input, props.multiline && styles.multi, props.style]} /></View>;
}
const styles = StyleSheet.create({ wrap: { gap: 8, marginBottom: 18 }, label: { color: colors.text, fontSize: 14, fontWeight: '600' }, optional: { color: colors.textMuted, fontWeight: '400' }, input: { minHeight: 50, borderWidth: 1, borderColor: colors.border, borderRadius: radius.sm, paddingHorizontal: 14, backgroundColor: colors.surface, color: colors.text, fontSize: 16 }, multi: { minHeight: 90, paddingTop: 14, textAlignVertical: 'top' } });
