import { Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, radius } from '@/theme';

export function ChoiceChips({ values, selected, onChange }: { values: string[]; selected?: string | readonly string[]; onChange(value: string): void }) {
  const selectedValues = Array.isArray(selected) ? selected : selected ? [selected] : [];
  return <View style={styles.row}>{values.map((value) => {
    const isSelected = selectedValues.includes(value);
    return <Pressable
      key={value}
      accessibilityRole="button"
      accessibilityState={{ selected: isSelected }}
      onPress={() => onChange(value)}
      style={[styles.chip, isSelected && styles.active]}
    ><Text style={[styles.text, isSelected && styles.activeText]}>{value}</Text></Pressable>;
  })}</View>;
}
const styles = StyleSheet.create({ row: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 }, chip: { paddingVertical: 10, paddingHorizontal: 16, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface }, active: { backgroundColor: colors.primary, borderColor: colors.primary }, text: { color: colors.textMuted }, activeText: { color: colors.white, fontWeight: '700' } });
