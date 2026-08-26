import { Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, radius } from '@/theme';

export function ChoiceChips({ values, selected, onChange }: { values: string[]; selected?: string; onChange(value: string): void }) {
  return <View style={styles.row}>{values.map((value) => <Pressable key={value} onPress={() => onChange(value)} style={[styles.chip, selected === value && styles.active]}><Text style={[styles.text, selected === value && styles.activeText]}>{value}</Text></Pressable>)}</View>;
}
const styles = StyleSheet.create({ row: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 }, chip: { paddingVertical: 10, paddingHorizontal: 16, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface }, active: { backgroundColor: colors.primary, borderColor: colors.primary }, text: { color: colors.textMuted }, activeText: { color: colors.white, fontWeight: '700' } });
