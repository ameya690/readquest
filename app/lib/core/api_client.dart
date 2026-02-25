import 'dart:typed_data';

import 'package:dio/dio.dart';

import 'models.dart';

/// Base URL of the ReadQuest API, set with
/// `--dart-define=API_BASE_URL=http://10.0.2.2:8000` (Android emulator) etc.
const apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://localhost:8000',
);

class ApiException implements Exception {
  ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  bool get isUnauthorized => statusCode == 401;

  @override
  String toString() => 'ApiException($statusCode): $message';
}

/// Everything the app needs from the backend. The reader depends on this
/// interface, so tests can drive it with an in-memory fake.
abstract interface class ReadQuestApi {
  Future<String> signup(String email, String password);
  Future<String> login(String email, String password);
  Future<List<Child>> listChildren();
  Future<Child> createChild({
    required String displayName,
    required List<String> interests,
    required String mascot,
  });
  Future<Story> generateStory(String childId);
  Future<Story> getStory(String storyId);
  Future<ReadingSession> startSession({required String childId, required String storyId});
  Future<UtteranceResult> postUtterance({
    required String sessionId,
    required int pageIdx,
    required int sentenceIdx,
    required Uint8List wav,
  });
  Future<SessionComplete> completeSession(String sessionId);
  Future<ProgressMap> progressMap(String childId);
  Future<void> postEvents(List<Json> events);
}

class HttpReadQuestApi implements ReadQuestApi {
  HttpReadQuestApi({
    required String? Function() token,
    String baseUrl = apiBaseUrl,
    Dio? dio,
  }) : _dio = dio ??
            Dio(
              BaseOptions(
                baseUrl: baseUrl,
                connectTimeout: const Duration(seconds: 5),
                receiveTimeout: const Duration(seconds: 30),
              ),
            ) {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          final t = token();
          if (t != null) options.headers['Authorization'] = 'Bearer $t';
          handler.next(options);
        },
      ),
    );
  }

  final Dio _dio;

  Future<T> _call<T>(Future<Response<dynamic>> Function() request, T Function(dynamic) parse) async {
    try {
      final res = await request();
      return parse(res.data);
    } on DioException catch (e) {
      final data = e.response?.data;
      final detail = data is Map<String, dynamic> ? data['detail']?.toString() : null;
      throw ApiException(
        detail ?? e.message ?? 'network error',
        statusCode: e.response?.statusCode,
      );
    }
  }

  @override
  Future<String> signup(String email, String password) => _call(
        () => _dio.post<Json>('/v1/auth/signup', data: {'email': email, 'password': password}),
        (d) => (d as Json)['access_token'] as String,
      );

  @override
  Future<String> login(String email, String password) => _call(
        () => _dio.post<Json>('/v1/auth/login', data: {'email': email, 'password': password}),
        (d) => (d as Json)['access_token'] as String,
      );

  @override
  Future<List<Child>> listChildren() => _call(
        () => _dio.get<List<dynamic>>('/v1/children'),
        (d) => (d as List<dynamic>).cast<Json>().map(Child.fromJson).toList(),
      );

  @override
  Future<Child> createChild({
    required String displayName,
    required List<String> interests,
    required String mascot,
  }) =>
      _call(
        () => _dio.post<Json>(
          '/v1/children',
          data: {'display_name': displayName, 'interests': interests, 'mascot': mascot},
        ),
        (d) => Child.fromJson(d as Json),
      );

  @override
  Future<Story> generateStory(String childId) => _call(
        () => _dio.post<Json>(
          '/v1/children/$childId/stories:generate',
          // LLM generation + validation + repair can take a while.
          options: Options(receiveTimeout: const Duration(seconds: 90)),
        ),
        (d) => Story.fromJson(d as Json),
      );

  @override
  Future<Story> getStory(String storyId) => _call(
        () => _dio.get<Json>('/v1/stories/$storyId'),
        (d) => Story.fromJson(d as Json),
      );

  @override
  Future<ReadingSession> startSession({required String childId, required String storyId}) =>
      _call(
        () => _dio.post<Json>('/v1/sessions', data: {'child_id': childId, 'story_id': storyId}),
        (d) => ReadingSession.fromJson(d as Json),
      );

  @override
  Future<UtteranceResult> postUtterance({
    required String sessionId,
    required int pageIdx,
    required int sentenceIdx,
    required Uint8List wav,
  }) =>
      _call(
        () => _dio.post<Json>(
          '/v1/sessions/$sessionId/utterances',
          data: FormData.fromMap({
            'page_idx': '$pageIdx',
            'sentence_idx': '$sentenceIdx',
            'audio': MultipartFile.fromBytes(
              wav,
              filename: 'utterance.wav',
              contentType: DioMediaType('audio', 'wav'),
            ),
          }),
        ),
        (d) => UtteranceResult.fromJson(d as Json),
      );

  @override
  Future<SessionComplete> completeSession(String sessionId) => _call(
        () => _dio.post<Json>('/v1/sessions/$sessionId/complete'),
        (d) => SessionComplete.fromJson(d as Json),
      );

  @override
  Future<ProgressMap> progressMap(String childId) => _call(
        () => _dio.get<Json>('/v1/children/$childId/progress-map'),
        (d) => ProgressMap.fromJson(d as Json),
      );

  @override
  Future<void> postEvents(List<Json> events) => _call(
        () => _dio.post<Json>('/v1/events', data: {'events': events}),
        (_) {},
      );
}
