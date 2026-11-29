class User {
  final String id;
  final String email;
  final String fullName;
  final String role;
  final bool isActive;
  final int credits;

  User({
    required this.id,
    required this.email,
    required this.fullName,
    required this.role,
    this.isActive = true,
    this.credits = 0,
  });

  factory User.fromJson(Map<String, dynamic> j) => User(
        id: '${j['id'] ?? ''}',
        email: '${j['email'] ?? ''}',
        fullName: '${j['full_name'] ?? j['fullName'] ?? ''}',
        role: '${j['role'] ?? 'user'}',
        isActive: j['is_active'] ?? true,
        credits: (j['credits'] ?? 0) is int
            ? j['credits'] as int
            : int.tryParse('${j['credits'] ?? 0}') ?? 0,
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'email': email,
        'full_name': fullName,
        'role': role,
        'is_active': isActive,
        'credits': credits,
      };
}
