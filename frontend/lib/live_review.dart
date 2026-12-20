import 'package:flutter/foundation.dart';

import 'config.dart';

/// A pinned ply is independent of the live snapshot and its two clocks.
/// The cache contains only a verified, immutable prefix of this game's moves.
class LiveReview extends ChangeNotifier {
  LiveReview({Future<Map<String, dynamic>> Function(String id)? fetch})
    : _fetch = fetch ?? ((id) => request('/games/$id/moves'));

  final Future<Map<String, dynamic>> Function(String id) _fetch;
  String? _id;
  int _generation = 0;
  List<String> _positions = [];
  List<String> _moves = [];
  int? _ply;
  bool loading = false;
  bool failed = false;
  int? get ply => _ply;
  bool get browsing => _ply != null;
  String? get fen => _ply == null ? null : _positions[_ply!];

  // Called while the owner is already updating the live snapshot.
  void bind(String? id) {
    if (id == _id) return;
    _generation++;
    _id = id;
    _positions = [];
    _moves = [];
    _ply = null;
    loading = failed = false;
  }

  void resume() {
    _generation++;
    _ply = null;
    loading = failed = false;
    notifyListeners();
  }

  Future<void> seek(int target, List<String> moves) async {
    final id = _id;
    if (id == null || target < 0) return;
    if (target >= moves.length) {
      resume();
      return;
    }
    if (loading) return;
    failed = false;
    if (target < _positions.length &&
        listEquals(_moves.take(target).toList(), moves.take(target).toList())) {
      _ply = target;
      notifyListeners();
      return;
    }
    final ticket = ++_generation;
    loading = true;
    notifyListeners();
    try {
      final data = await _fetch(id);
      if (ticket != _generation) return;
      final rows = data['items'] as List;
      final positions = [data['initialFen'] as String];
      final verified = <String>[];
      for (var i = 0; i < rows.length && i < moves.length; i++) {
        final row = rows[i];
        if (row['ply'] != i + 1 || row['uci'] != moves[i]) break;
        verified.add(moves[i]);
        positions.add(row['fen'] as String);
      }
      if (verified.length < target)
        throw const FormatException('Incomplete history');
      _positions = positions;
      _moves = verified;
      _ply = target;
    } catch (_) {
      if (ticket == _generation) failed = true;
    } finally {
      if (ticket == _generation) {
        loading = false;
        notifyListeners();
      }
    }
  }

  @override
  void dispose() {
    _generation++;
    super.dispose();
  }
}
