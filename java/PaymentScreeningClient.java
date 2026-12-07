import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

/**
 * Minimal example of how a Java payment system calls the screening service.
 * Java 11+ (uses java.net.http). No external libraries.
 *
 * In real code: parse the JSON responses with Jackson/Gson instead of string checks,
 * and persist the payment status in your database.
 */
public class PaymentScreeningClient {

    private static final String BASE_URL = "http://127.0.0.1:8000";
    private final HttpClient http = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(5)).build();

    /** Step 1: send the payment for screening. Returns the raw JSON case. */
    public String screen(String paymentId, double amount, String currency,
                         String senderName, String senderCountry,
                         String beneficiaryName, String beneficiaryCountry) throws Exception {
        String json = String.format(
            "{\"payment_id\":\"%s\",\"amount\":%s,\"currency\":\"%s\",\"parties\":["
          + "{\"role\":\"SENDER\",\"name\":\"%s\",\"country\":\"%s\",\"type\":\"individual\"},"
          + "{\"role\":\"BENEFICIARY\",\"name\":\"%s\",\"country\":\"%s\",\"type\":\"entity\"}]}",
            paymentId, amount, currency, senderName, senderCountry, beneficiaryName, beneficiaryCountry);

        HttpRequest req = HttpRequest.newBuilder(URI.create(BASE_URL + "/screen"))
                .timeout(Duration.ofSeconds(60))   // LLM calls can take a few seconds
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(json)).build();
        return http.send(req, HttpResponse.BodyHandlers.ofString()).body();
    }

    /** Step 2 (called from your review UI backend): reviewer clicked a button. */
    public String review(String caseId, String action, String reviewer, String reason) throws Exception {
        String json = String.format(
            "{\"action\":\"%s\",\"reviewer\":\"%s\",\"reason\":\"%s\"}", action, reviewer, reason);
        HttpRequest req = HttpRequest.newBuilder(URI.create(BASE_URL + "/cases/" + caseId + "/review"))
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(json)).build();
        HttpResponse<String> resp = http.send(req, HttpResponse.BodyHandlers.ofString());
        if (resp.statusCode() == 409) {
            throw new IllegalStateException("Review not allowed: " + resp.body());
        }
        return resp.body();
    }

    /** Step 3: fetch the audit trail JSON for a case. */
    public String audit(String caseId) throws Exception {
        HttpRequest req = HttpRequest.newBuilder(URI.create(BASE_URL + "/cases/" + caseId + "/audit")).GET().build();
        return http.send(req, HttpResponse.BodyHandlers.ofString()).body();
    }

    public static void main(String[] args) throws Exception {
        PaymentScreeningClient client = new PaymentScreeningClient();

        String caseJson = client.screen("PAY-2001", 98000, "USD",
                "Global Imports Inc", "USA", "Victor Petrenko", "Russia");
        System.out.println("Screening result:\n" + caseJson);

        // Demo-only string check. Use a JSON library to read "status" properly.
        if (caseJson.contains("\"status\":\"CLEARED\"")) {
            System.out.println("-> CLEARED: release the payment.");
        } else {
            System.out.println("-> PENDING_REVIEW: hold the payment; it now appears in the review queue.");
            // Later, when the reviewer acts in the UI:
            // client.review("CASE-XXXXXXXX", "REJECT", "bob", "Confirmed match to listed individual");
        }
    }
}
