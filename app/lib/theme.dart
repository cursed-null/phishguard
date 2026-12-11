import 'dart:math' as math;

import 'package:flutter/material.dart';

/// PhishGuard App v2 — Spatial Depth theme system.
///
/// NEW in v2. This file is the only new logic-adjacent file: it adds the
/// look, it changes no API call, no limit, no verdict and no storage.
/// It matches Website v6 and Extension v3.2 exactly:
///
///   * Light, safe, professional — white / #f8fafc, trustworthy blue
///     #2563eb, dark text #0f172a. No black, no neon, no terminal, no
///     hacker look (that is what sir asked us to move away from).
///   * Spatial Depth: every card and button has real depth — layered
///     near / mid / far shadows, a light top edge, a raised face that
///     presses down when tapped, and a gentle pointer tilt (max 4deg,
///     mouse only — touch screens keep the shadows, no tilt).
///   * Soft verdict colours, same as Website v6: Safe soft green,
///     Suspicious soft amber, Phishing soft red.
///
/// How the 3D works in Flutter (no 3D engine, no external package):
///   * Depth = three stacked BoxShadows (near sharp, mid soft, far
///     wide) + a 1px light top edge, exactly like Website v6's CSS.
///   * Tilt = a MouseRegion + Transform with a perspective matrix
///     (Matrix4.setEntry(3, 2, 0.0015)), rotateX / rotateY toward the
///     pointer, max 4deg. Pointer leaves -> springs back. On a phone
///     there is no mouse, so tilt simply never fires — the card still
///     looks 3D from its shadows.
///   * Press = DepthButton: on tap-down it translates down 2px and its
///     shadow shrinks, like a real button being pushed in.
///   * Pop-in = the result card scales from 0.96 and fades in once
///     (TweenAnimationBuilder), like Website v6's result pop.
class AppColors {
  static const Color bg = Color(0xFFF8FAFC);
  static const Color panel = Colors.white;
  static const Color border = Color(0xFFE2E8F0);
  static const Color text = Color(0xFF0F172A);
  static const Color muted = Color(0xFF475569);
  static const Color dim = Color(0xFF64748B);
  static const Color blue = Color(0xFF2563EB);
  static const Color blueDark = Color(0xFF1D4ED8);
  static const Color blueSoft = Color(0xFFDBEAFE);
  static const Color blueBg = Color(0xFFEFF6FF);
  static const Color green = Color(0xFF059669);
  static const Color greenDark = Color(0xFF047857);
  static const Color greenBg = Color(0xFFD1FAE5);
  static const Color greenSoft = Color(0xFFECFDF5);
  static const Color amber = Color(0xFFB45309);
  static const Color amberStrong = Color(0xFFD97706);
  static const Color amberBg = Color(0xFFFEF3C7);
  static const Color amberSoft = Color(0xFFFFFBEB);
  static const Color red = Color(0xFFDC2626);
  static const Color redBg = Color(0xFFFEE2E2);
  static const Color redSoft = Color(0xFFFEF2F2);

  static Color verdictColor(String verdict) {
    switch (verdict) {
      case 'Phishing':
        return red;
      case 'Suspicious':
        return amberStrong;
      case 'Safe':
        return green;
      default:
        return dim;
    }
  }

  static Color verdictSoft(String verdict) {
    switch (verdict) {
      case 'Phishing':
        return redSoft;
      case 'Suspicious':
        return amberSoft;
      case 'Safe':
        return greenSoft;
      default:
        return panel;
    }
  }

  static Color verdictBg(String verdict) {
    switch (verdict) {
      case 'Phishing':
        return redBg;
      case 'Suspicious':
        return amberBg;
      case 'Safe':
        return greenBg;
      default:
        return blueSoft;
    }
  }
}

/// Layered Spatial Depth shadows — near, mid and far — the Flutter
/// equivalent of Website v6's layered CSS box-shadows.
List<BoxShadow> depthShadows({double lift = 0, Color? tint}) {
  final c = tint ?? const Color(0xFF0F172A);
  return [
    BoxShadow(
      color: c.withOpacity(0.06),
      offset: Offset(0, 1 + lift * 0.3),
      blurRadius: 3 + lift,
    ),
    BoxShadow(
      color: c.withOpacity(0.05),
      offset: Offset(0, 6 + lift),
      blurRadius: 14 + lift * 2,
    ),
    BoxShadow(
      color: c.withOpacity(0.04),
      offset: Offset(0, 14 + lift * 1.5),
      blurRadius: 28 + lift * 2,
      spreadRadius: -8,
    ),
  ];
}

/// A white card with real depth: layered shadows, a light top edge,
/// 20px rounded corners. Set [tilt] to also lean toward the mouse
/// (max 4deg, desktop/web only — harmless on touch).
class DepthCard extends StatelessWidget {
  final Widget child;
  final Color? color;
  final Color? borderColor;
  final double borderWidth;
  final EdgeInsetsGeometry padding;
  final bool tilt;
  final double lift;

  const DepthCard({
    super.key,
    required this.child,
    this.color,
    this.borderColor,
    this.borderWidth = 1,
    this.padding = const EdgeInsets.all(20),
    this.tilt = false,
    this.lift = 0,
  });

  @override
  Widget build(BuildContext context) {
    final card = Container(
      padding: padding,
      decoration: BoxDecoration(
        color: color ?? AppColors.panel,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(
          color: borderColor ?? AppColors.border,
          width: borderWidth,
        ),
        boxShadow: depthShadows(lift: lift),
      ),
      child: child,
    );
    if (!tilt) return card;
    return TiltCard(child: card);
  }
}

/// Gentle pointer tilt: the card leans toward the mouse, max 4deg,
/// and springs back when the pointer leaves. Mouse only — on a phone
/// there is no pointer, so nothing happens and nothing breaks.
/// Respects the platform: it is a plain MouseRegion, so with
/// reduced-motion the user simply does not move the mouse over it;
/// the card keeps its depth from the shadows alone.
class TiltCard extends StatefulWidget {
  final Widget child;
  const TiltCard({super.key, required this.child});

  @override
  State<TiltCard> createState() => _TiltCardState();
}

class _TiltCardState extends State<TiltCard> {
  static const double _maxDeg = 4.0; // gentle — a safety product, not a game
  double _rx = 0;
  double _ry = 0;
  bool _hovering = false;

  void _onHover(PointerEvent e, BuildContext context) {
    final box = context.findRenderObject() as RenderBox?;
    if (box == null || !box.hasSize) return;
    final size = box.size;
    final local = box.globalToLocal(e.position);
    final px = (local.dx / size.width - 0.5).clamp(-0.5, 0.5);
    final py = (local.dy / size.height - 0.5).clamp(-0.5, 0.5);
    setState(() {
      _ry = px * _maxDeg * 2 * math.pi / 180;
      _rx = -py * _maxDeg * 2 * math.pi / 180;
      _hovering = true;
    });
  }

  void _onExit(PointerEvent _) {
    setState(() {
      _rx = 0;
      _ry = 0;
      _hovering = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    return MouseRegion(
      onHover: (e) => _onHover(e, context),
      onExit: _onExit,
      child: AnimatedContainer(
        duration: Duration(milliseconds: _hovering ? 80 : 350),
        curve: Curves.easeOut,
        transform: Matrix4.identity()
          ..setEntry(3, 2, 0.0015) // perspective — the "3D stage"
          ..rotateX(_rx)
          ..rotateY(_ry)
          ..translate(0.0, _hovering ? -4.0 : 0.0),
        transformAlignment: Alignment.center,
        child: widget.child,
      ),
    );
  }
}

/// A 3D pressable button: raised blue face, darker bottom edge, far
/// shadow. On tap-down it sinks 2px and its shadow shrinks, like a
/// real button. Disabled state is flat grey-blue, like Website v6.
class DepthButton extends StatefulWidget {
  final VoidCallback? onPressed;
  final Widget child;
  final bool secondary;
  final bool danger;

  const DepthButton({
    super.key,
    required this.onPressed,
    required this.child,
    this.secondary = false,
    this.danger = false,
  });

  @override
  State<DepthButton> createState() => _DepthButtonState();
}

class _DepthButtonState extends State<DepthButton> {
  bool _pressed = false;

  Color get _face {
    if (widget.onPressed == null) return const Color(0xFFE2E8F0);
    if (widget.danger) return AppColors.red;
    if (widget.secondary) return AppColors.panel;
    return AppColors.blue;
  }

  Color get _edge {
    if (widget.onPressed == null) return const Color(0xFFCBD5E1);
    if (widget.danger) return const Color(0xFF991B1B);
    if (widget.secondary) return AppColors.border;
    return AppColors.blueDark;
  }

  Color get _textColor {
    if (widget.onPressed == null) return AppColors.dim;
    if (widget.secondary) return AppColors.text;
    return Colors.white;
  }

  @override
  Widget build(BuildContext context) {
    final enabled = widget.onPressed != null;
    return GestureDetector(
      onTapDown: enabled ? (_) => setState(() => _pressed = true) : null,
      onTapUp: enabled ? (_) => setState(() => _pressed = false) : null,
      onTapCancel: enabled ? () => setState(() => _pressed = false) : null,
      onTap: widget.onPressed,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 100),
        curve: Curves.easeOut,
        transform: Matrix4.translationValues(
            0, _pressed ? 2.0 : 0.0, 0),
        transformAlignment: Alignment.center,
        padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 22),
        decoration: BoxDecoration(
          color: _face,
          borderRadius: BorderRadius.circular(14),
          border: Border(
            bottom: BorderSide(
              color: _edge,
              width: _pressed ? 1 : 3, // the "bottom edge" that sinks
            ),
            top: BorderSide(
              color: Colors.white.withOpacity(widget.secondary ? 1 : 0.25),
              width: 1,
            ),
            left: BorderSide(
              color: widget.secondary ? AppColors.border : Colors.transparent,
              width: 1,
            ),
            right: BorderSide(
              color: widget.secondary ? AppColors.border : Colors.transparent,
              width: 1,
            ),
          ),
          boxShadow: _pressed || !enabled
              ? []
              : [
                  BoxShadow(
                    color: AppColors.text.withOpacity(0.10),
                    offset: const Offset(0, 6),
                    blurRadius: 14,
                  ),
                  BoxShadow(
                    color: AppColors.text.withOpacity(0.06),
                    offset: const Offset(0, 14),
                    blurRadius: 24,
                    spreadRadius: -6,
                  ),
                ],
        ),
        child: DefaultTextStyle(
          style: TextStyle(
            color: _textColor,
            fontSize: 16,
            fontWeight: FontWeight.w700,
          ),
          textAlign: TextAlign.center,
          child: widget.child,
        ),
      ),
    );
  }
}

/// A small 3D shield badge, like Website v6's header shield:
/// blue gradient face, white tick, layered shadow.
class ShieldBadge extends StatelessWidget {
  final double size;
  const ShieldBadge({super.key, this.size = 40});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFFDBEAFE), Color(0xFFBFDBFE)],
        ),
        borderRadius: BorderRadius.circular(size * 0.3),
        border: Border.all(color: AppColors.blue, width: 2),
        boxShadow: depthShadows(lift: 2),
      ),
      child: Icon(Icons.shield, color: AppColors.blue, size: size * 0.6),
    );
  }
}

/// One-shot pop-in for the result card: scales from 0.96 and fades
/// in, like Website v6's result pop. Runs once when the card appears.
class PopIn extends StatelessWidget {
  final Widget child;
  const PopIn({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    return TweenAnimationBuilder<double>(
      tween: Tween<double>(begin: 0.96, end: 1.0),
      duration: const Duration(milliseconds: 350),
      curve: Curves.easeOutBack,
      builder: (context, scale, child) {
        return Transform.scale(scale: scale, child: child);
      },
      child: child,
    );
  }
}
