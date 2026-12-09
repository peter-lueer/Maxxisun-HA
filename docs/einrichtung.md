# Einrichtung und Anmeldung

Diese Seite erklärt, wie die Maxxisun-Integration installiert und eine CCU in Home Assistant verbunden wird.
Englische Fassung: [setup.md](setup.md).

## Voraussetzungen

- Home Assistant mit installiertem [HACS](https://hacs.xyz/).
- Eine CCU, die online und bei Maxxisun registriert ist:
  - **CCUv1**: Du kannst dich auf maxxisun.app mit E-Mail-Adresse und CCU-ID anmelden.
  - **CCUv2**: Das Gerät ist in der Maxxicharge-App eingerichtet.
- Home Assistant braucht Internetzugang. Die Integration spricht mit der Maxxisun-Cloud
  (`maxxisun.app:3000` für CCUv1, `api.maxxisun.app:3000` für CCUv2), nicht mit der CCU im eigenen Netz.

## 1. Integration installieren

1. HACS öffnen, das Menü (⋮) öffnen und **Benutzerdefinierte Repositories** wählen.
2. `https://github.com/peter-lueer/Maxxisun-HA` mit dem Typ **Integration** hinzufügen.
3. In HACS nach **Maxxisun** suchen, herunterladen und Home Assistant neu starten.

## 2. Integration hinzufügen

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen** öffnen und nach **Maxxisun** suchen.
2. Die Generation der CCU wählen:
   - **CCUv1 (maxxisun.app, E-Mail + CCU-ID)**
   - **CCUv2 (Maxxicharge-App-Konto, E-Mail-Code)**

Welche habe ich? In der Maxxicharge-App beginnt der Gerätename einer CCUv2 mit `ccu2-`,
der einer CCUv1 mit `maxxi-`.

## 3a. Anmeldung für eine CCUv1

| Feld | Bedeutung |
|---|---|
| E-Mail | E-Mail-Adresse deines Maxxisun-Kontos |
| CCU | Die CCU-ID, mit der du dich auch auf maxxisun.app anmeldest |
| Intervall (s) | Wie oft Daten abgerufen werden, 5 bis 600 Sekunden, Standard 30 |
| SSL ignorieren | Siehe [SSL ignorieren](#ssl-ignorieren) |

Es gibt kein Passwort und keinen Bestätigungscode. Home Assistant speichert E-Mail-Adresse, CCU-ID und das
Sitzungstoken. Läuft das Token ab, meldet sich die Integration selbst neu an.

## 3b. Anmeldung für eine CCUv2

Die Anmeldung läuft wie in der Maxxicharge-App: mit einem Code, der per E-Mail kommt.

1. Die **E-Mail-Adresse deines Maxxicharge-App-Kontos**, das Intervall und bei Bedarf „SSL ignorieren“
   eingeben. Nach dem Absenden schickt das Backend einen Bestätigungscode an diese Adresse.
2. Den **Bestätigungscode** aus der E-Mail eingeben.
3. Hat das Konto mehrere CCUv2-Geräte, das **Gerät auswählen**. Bei nur einem Gerät entfällt dieser Schritt.

Gut zu wissen:

- Home Assistant zählt als eine angemeldete Sitzung, wie ein Handy mit der App. Erscheint die Meldung
  *„Maximale Anzahl an Logins erreicht“*, **Andere Sitzungen abmelden** ankreuzen und den Code erneut
  eingeben. Das meldet auch die App auf deinen Handys ab; dort musst du dich neu anmelden.
- Es werden nur CCUv2-Geräte angeboten. Eine CCUv1 im selben Konto wird über die CCUv1-Anmeldung hinzugefügt.
- Jedes Gerät kann einmal hinzugefügt werden. Für eine weitere CCUv2 desselben Kontos „Integration
  hinzufügen“ erneut starten; für jeden Durchlauf kommt ein neuer Code.
- Home Assistant speichert die E-Mail-Adresse und das Sitzungstoken, nicht den Code.

## 4. Optionen später ändern

Unter **Einstellungen → Geräte & Dienste → Maxxisun → Konfigurieren** lassen sich Intervall und
„SSL ignorieren“ ändern. Die Integration wird nach dem Speichern neu geladen. Eine neue Anmeldung ist nicht
nötig.

## Erneute Anmeldung (CCUv2)

Ist die Sitzung einer CCUv2 nicht mehr gültig (zum Beispiel nach „Andere Sitzungen abmelden“ in der App),
zeigt Home Assistant beim Eintrag **Erneute Authentifizierung erforderlich**.

1. Die Benachrichtigung oder den Eintrag öffnen und **Erneut authentifizieren** wählen.
2. Bestätigen. Ein neuer Code geht an die E-Mail-Adresse des Eintrags.
3. Den Code eingeben.

Die E-Mail-Adresse lässt sich hier nicht ändern. Die neue Anmeldung wird nur übernommen, wenn das Konto das
Gerät des Eintrags noch enthält. Soll ein Gerät zu einem anderen Konto wechseln, den Eintrag löschen und neu
hinzufügen.

Eine CCUv1 braucht das nicht: Ihr Token wird automatisch erneuert. Schlägt das fehl (zum Beispiel weil die
CCU-ID nicht mehr gültig ist), folgt der nächste Versuch nach 60 Sekunden, danach mit wachsenden Pausen bis zu
einer Stunde.

## SSL ignorieren

„SSL ignorieren“ schaltet die Prüfung des Server-Zertifikats ab. Lass die Option aus, solange die Verbindung
nicht an einem Zertifikatsfehler scheitert. Mit eingeschalteter Option ist die Verbindung weiterhin
verschlüsselt, Home Assistant prüft aber nicht mehr, ob es wirklich mit dem Maxxisun-Server spricht.

## Fehlermeldungen

| Meldung | Bedeutung | Was tun |
|---|---|---|
| Verbindung fehlgeschlagen | Der Maxxisun-Server hat nicht geantwortet oder die Anfrage lief in ein Timeout | Internetverbindung von Home Assistant prüfen und später erneut versuchen; bei Zertifikatsfehlern siehe „SSL ignorieren“ |
| Anmeldung fehlgeschlagen | Der Server hat die Anmeldung abgelehnt | CCUv1: E-Mail-Adresse und CCU-ID prüfen. CCUv2: neuen Code anfordern |
| Kein Token erhalten | CCUv1: Der Server hat die Anfrage angenommen, aber kein Token geschickt | Später erneut versuchen |
| Kein Konto für diese E-Mail gefunden | CCUv2: Die E-Mail-Adresse ist nicht bekannt | Die Adresse des Maxxicharge-App-Kontos verwenden |
| Bestätigungscode ungültig | CCUv2: Der Code ist falsch oder abgelaufen | Den neuesten Code eingeben oder neu starten, um einen neuen zu bekommen |
| Maximale Anzahl an Logins erreicht | CCUv2: zu viele Sitzungen für dieses Konto | „Andere Sitzungen abmelden“ ankreuzen und den Code erneut eingeben |
| Keine Geräte im Konto gefunden | CCUv2: Das Konto hat keine CCUv2 | Gerät in der App prüfen; eine CCUv1 nutzt die CCUv1-Anmeldung |
| Gerät ist bereits eingerichtet | Für diese CCU gibt es schon einen Eintrag | Den vorhandenen Eintrag verwenden |
| Das Gerät dieses Eintrags wurde im Konto nicht gefunden | Erneute Anmeldung mit einem Konto, das das Gerät nicht enthält | Mit dem Konto anmelden, zu dem das Gerät gehört |

## Debug-Protokoll

Für einen Fehlerbericht unter **Einstellungen → Geräte & Dienste → Maxxisun → ⋮ → Debug-Protokollierung
aktivieren** das Protokoll einschalten, den Fehler nachstellen und wieder ausschalten. Home Assistant bietet
die Protokolldatei dann zum Download an. Tokens stehen nicht im Protokoll; prüfe die Datei vor dem Teilen auf
deine E-Mail-Adresse.
