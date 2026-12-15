import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:footpath_cebu/data/network/authenticated_api_client.dart';
import 'package:footpath_cebu/data/repositories/api_injury_repository.dart';
import 'package:footpath_cebu/domain/entities/injury_record.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

Map<String, dynamic> _injuryJson({
  String status = 'ACTIVE',
  String reviewStatus = 'PENDING',
}) => {
  'id': 'injury-1',
  'playerId': 'player-1',
  'playerName': 'Ana Santos',
  'description': 'Sprained ankle',
  'bodyPart': 'Left ankle',
  'status': status,
  'occurredOn': '2026-08-27',
  'resolvedOn': null,
  'notes': '',
  'reviewStatus': reviewStatus,
  'reporterName': 'Ana Santos',
  'reporterRole': 'PLAYER',
  'rejectionReason': '',
  'reviewedAt': null,
  'archivedAt': null,
  'pendingStatusUpdate': null,
  'canEditPending': reviewStatus == 'PENDING',
  'canReview': false,
  'canEditConfirmed': false,
  'canArchive': false,
  'canRequestStatusUpdate': reviewStatus == 'CONFIRMED',
  'createdAt': '2026-08-27T08:00:00Z',
  'updatedAt': '2026-08-27T08:00:00Z',
};

AuthenticatedApiClient _api(http.Client client) => AuthenticatedApiClient(
  identityProvider: () =>
      ApiIdentity(uid: 'user-1', getIdToken: (_) async => 'id-token'),
  httpClient: client,
);

void main() {
  test(
    'uploads, replaces, fetches and removes a private attachment with the player unlock',
    () async {
      final requests = <http.Request>[];
      final file = InjuryUpload(
        bytes: Uint8List.fromList([1, 2, 3]),
        contentType: 'application/pdf',
        name: 'personal.pdf',
      );
      final repository = ApiInjuryRepository(
        api: _api(
          MockClient((request) async {
            requests.add(request);
            if (request.method == 'GET') {
              return http.Response.bytes(
                file.bytes,
                200,
                headers: {'content-type': 'application/pdf'},
              );
            }
            return http.Response(
              jsonEncode({
                ..._injuryJson(),
                'attachmentType': 'application/pdf',
                'canManageAttachment': true,
              }),
              200,
            );
          }),
        ),
        unlockTokenFor: (playerId) => 'grant-$playerId',
      );
      final draft = InjuryRecord.fromJson({..._injuryJson(), 'id': null});
      final saved = await repository.saveInjury(draft, attachment: file);
      expect(saved.attachmentType, 'application/pdf');
      expect(saved.canManageAttachment, isTrue);
      await repository.saveInjury(saved, attachment: file);
      expect(await repository.fetchAttachment(saved), file.bytes);
      await repository.saveInjury(saved, removeAttachment: true);
      expect(requests.map((r) => r.method), ['POST', 'PUT', 'GET', 'PUT']);
      for (final request in requests) {
        expect(request.headers['X-Player-Unlock'], 'grant-player-1');
        expect(request.headers['Authorization'], 'Bearer id-token');
      }
      for (final request in requests.take(2)) {
        expect(
          request.headers['Content-Type'],
          startsWith('multipart/form-data'),
        );
        final body = utf8.decode(request.bodyBytes);
        expect(body, contains('name="attachment"'));
        expect(body, contains('filename="injury-report.pdf"'));
        expect(body, isNot(contains(file.name)));
        expect(body, contains('player-1'));
        expect(body, contains('Sprained ankle'));
      }
      expect(requests[2].url.path, '/api/injuries/injury-1/attachment/');
      expect(jsonDecode(requests.last.body)['removeAttachment'], isTrue);
    },
  );

  test('rejects an empty, oversized or unsupported injury file', () {
    for (final (size, type) in [
      (0, 'image/png'),
      (50 * 1024 * 1024 + 1, 'image/jpeg'),
      (1, 'text/plain'),
    ]) {
      expect(
        () => InjuryUpload(
          bytes: Uint8List(size),
          contentType: type,
          name: 'test',
        ),
        throwsFormatException,
      );
    }
  });

  test(
    'submits a targeted Pending report with the player unlock token',
    () async {
      late http.Request captured;
      final repository = ApiInjuryRepository(
        api: _api(
          MockClient((request) async {
            captured = request;
            return http.Response(jsonEncode(_injuryJson()), 201);
          }),
        ),
        unlockTokenFor: (playerId) => 'unlock-$playerId',
      );
      final draft = InjuryRecord(
        playerId: 'player-1',
        description: 'Sprained ankle',
        bodyPart: 'Left ankle',
        status: InjuryStatus.active,
        occurredOn: DateTime(2026, 8, 27),
      );

      final saved = await repository.saveInjury(draft);

      expect(captured.method, 'POST');
      expect(captured.url.path, '/api/injuries/');
      expect(captured.headers['X-Player-Unlock'], 'unlock-player-1');
      final body = jsonDecode(captured.body) as Map<String, dynamic>;
      expect(body['playerId'], 'player-1');
      expect(body['status'], 'ACTIVE');
      expect(saved.reviewStatus, InjuryReportStatus.pending);
    },
  );

  test(
    'uses dedicated recovery request and Coordinator review endpoints',
    () async {
      final captured = <http.Request>[];
      final repository = ApiInjuryRepository(
        api: _api(
          MockClient((request) async {
            captured.add(request);
            if (request.url.path.endsWith('/status-updates/')) {
              return http.Response(
                jsonEncode({
                  'id': 'update-1',
                  'proposedStatus': 'RECOVERING',
                  'proposedResolvedOn': null,
                  'notes': 'Light training started.',
                  'reviewStatus': 'PENDING',
                  'submittedByName': 'Ana Santos',
                  'submittedByRole': 'PLAYER',
                  'rejectionReason': '',
                  'createdAt': '2026-08-28T08:00:00Z',
                }),
                201,
              );
            }
            return http.Response(
              jsonEncode(
                _injuryJson(status: 'RECOVERING', reviewStatus: 'CONFIRMED'),
              ),
              200,
            );
          }),
        ),
        unlockTokenFor: (playerId) => 'unlock-$playerId',
      );
      final injury = InjuryRecord(
        id: 'injury-1',
        playerId: 'player-1',
        description: 'Sprained ankle',
        status: InjuryStatus.active,
        occurredOn: DateTime(2026, 8, 27),
        reviewStatus: InjuryReportStatus.confirmed,
      );

      final update = await repository.requestStatusUpdate(
        injury,
        const InjuryStatusUpdateDraft(
          proposedStatus: InjuryStatus.recovering,
          notes: 'Light training started.',
        ),
      );
      final reviewed = await repository.reviewStatusUpdate(
        'injury-1',
        update.id,
        approve: true,
      );

      expect(captured[0].url.path, '/api/injuries/injury-1/status-updates/');
      expect(captured[0].headers['X-Player-Unlock'], 'unlock-player-1');
      expect(
        (jsonDecode(captured[0].body)
            as Map<String, dynamic>)['proposedStatus'],
        'RECOVERING',
      );
      expect(
        captured[1].url.path,
        '/api/injuries/injury-1/status-updates/update-1/review/',
      );
      expect(
        (jsonDecode(captured[1].body) as Map<String, dynamic>)['action'],
        'APPROVE',
      );
      expect(reviewed.status, InjuryStatus.recovering);
    },
  );
}
