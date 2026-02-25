import 'package:flutter_test/flutter_test.dart';
import 'package:readquest/mascot/mascot_mood.dart';

void main() {
  test('every mood maps to a valid rig mood', () {
    for (final m in MascotMood.values) {
      expect(riveMoodValue[m], isNotNull, reason: m.name);
      expect(riveMoodValue[m], inInclusiveRange(0, 9));
      expect(moodEmoji[m], isNotNull);
    }
  });

  test('miscues never show the sad face', () {
    expect(riveMoodValue[MascotMood.attention], isNot(riveSadMood));
    expect(riveMoodValue.values, isNot(contains(riveSadMood)));
  });

  test('mascot lookup falls back to Owly', () {
    expect(Mascot.fromName('kiko'), Mascot.kiko);
    expect(Mascot.fromName('nope'), Mascot.owly);
  });
}
