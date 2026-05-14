/**
 * TriageBotCallout — the bridge between the Salesforce UI (LWC) and
 * the external Python bot hosted at mikecutillo.vercel.app.
 *
 * Why this exists:
 *   Salesforce LWC components cannot make HTTP calls to external domains
 *   directly from the browser (Content Security Policy blocks it). The
 *   standard pattern is: LWC -> Apex method -> Http callout -> external URL.
 *   Apex runs server-side in Salesforce, so it can make outbound HTTP calls
 *   to any domain registered as a Remote Site Setting.
 *
 * Security note:
 *   `with sharing` enforces record-level access via the current user's
 *   permissions. The callout itself is fixed to a known endpoint defined
 *   in a Remote Site Setting (see remoteSiteSettings/VercelTriageBot).
 */
public with sharing class TriageBotCallout {

    private static final String ENDPOINT = 'https://centralreach-bot-demo.vercel.app/api/triage';
    private static final Integer TIMEOUT_MS = 60000;  // 60s — bot cold-start can be slow

    @AuraEnabled(cacheable=false)
    public static String triageAccount(String accountName) {
        if (String.isBlank(accountName)) {
            throw new AuraHandledException('accountName is required');
        }

        Http http = new Http();
        HttpRequest req = new HttpRequest();
        req.setEndpoint(ENDPOINT);
        req.setMethod('POST');
        req.setHeader('Content-Type', 'application/json');
        req.setTimeout(TIMEOUT_MS);

        Map<String, Object> body = new Map<String, Object>{
            'account' => accountName,
            'write' => false
        };
        req.setBody(JSON.serialize(body));

        try {
            HttpResponse res = http.send(req);
            if (res.getStatusCode() >= 400) {
                throw new AuraHandledException(
                    'Triage endpoint returned ' + res.getStatusCode() + ': ' + res.getBody()
                );
            }
            return res.getBody();
        } catch (CalloutException e) {
            throw new AuraHandledException('Callout failed: ' + e.getMessage());
        }
    }
}
