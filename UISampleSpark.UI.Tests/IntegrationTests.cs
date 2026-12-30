using System.Net;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.Caching.Memory;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.DependencyInjection.Extensions;
using UISampleSpark.UI.Integrations;

namespace UISampleSpark.UI.Tests;

[TestClass]
[DoNotParallelize]
public sealed class IntegrationTests
{
    private sealed class StubClient(Func<CancellationToken, Task<JokeDto>> get) : IJokeClient
    {
        public Task<JokeDto> GetAsync(CancellationToken cancellationToken) => get(cancellationToken);
    }

    private sealed class TestFactory(IJokeClient client, bool requireKey) : WebApplicationFactory<Program>
    {
        protected override void ConfigureWebHost(IWebHostBuilder builder)
        {
            builder.ConfigureAppConfiguration((_, configuration) =>
                configuration.AddInMemoryCollection(new Dictionary<string, string?>
                {
                    ["ApiSecurity:RequireApiKey"] = requireKey.ToString(),
                    ["ApiSecurity:ApiKeys:0"] = "integration-test-key"
                }));
            builder.ConfigureServices(services =>
            {
                services.RemoveAll<IJokeClient>();
                services.AddSingleton(client);
            });
        }
    }

    private static TestFactory CreateFactory(IJokeClient client, bool requireKey = false) => new(client, requireKey);

    [TestMethod]
    public async Task Integration_ReturnsNormalizedData()
    {
        await using var factory = CreateFactory(new StubClient(_ => Task.FromResult(new JokeDto("A test joke.", "Programming"))));
        using HttpClient client = factory.CreateClient();
        JokeDto? joke = await client.GetFromJsonAsync<JokeDto>("/api/integrations/joke").ConfigureAwait(false);
        Assert.AreEqual("A test joke.", joke?.Text);
    }

    [TestMethod]
    [DataRow(false, HttpStatusCode.BadGateway)]
    [DataRow(true, HttpStatusCode.GatewayTimeout)]
    public async Task IntegrationFailures_ReturnSanitizedProblemDetails(bool timeout, HttpStatusCode expected)
    {
        Exception error = timeout ? new TaskCanceledException("private-provider-detail")
            : new HttpRequestException("private-provider-detail");
        await using var factory = CreateFactory(new StubClient(_ => Task.FromException<JokeDto>(error)));
        using HttpClient client = factory.CreateClient();
        using HttpResponseMessage response = await client.GetAsync("/api/integrations/joke").ConfigureAwait(false);
        Assert.AreEqual(expected, response.StatusCode);
        Assert.AreEqual("application/problem+json", response.Content.Headers.ContentType?.MediaType);
        string text = await response.Content.ReadAsStringAsync().ConfigureAwait(false);
        Assert.IsFalse(text.Contains("private-provider-detail", StringComparison.Ordinal));
        ProblemDetails? problem = JsonSerializer.Deserialize<ProblemDetails>(text);
        Assert.AreEqual((int)expected, problem?.Status);
    }

    [TestMethod]
    public async Task Integration_UsesExistingApiKeyProtection()
    {
        int calls = 0;
        await using var factory = CreateFactory(new StubClient(_ =>
        {
            calls++;
            return Task.FromResult(new JokeDto("Test", "Programming"));
        }), requireKey: true);
        using HttpClient client = factory.CreateClient(new WebApplicationFactoryClientOptions { HandleCookies = false });
        using HttpResponseMessage response = await client.GetAsync("/api/integrations/joke").ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.Unauthorized, response.StatusCode);
        Assert.AreEqual(0, calls);
    }

    private sealed class Handler(Func<HttpRequestMessage, HttpResponseMessage> send) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken) =>
            Task.FromResult(send(request));
    }

    [TestMethod]
    public async Task JokeClient_UsesFixedSafeModeUrlAndCachesSuccessfulResults()
    {
        int calls = 0;
        using var handler = new Handler(request =>
        {
            calls++;
            Assert.AreEqual("https://v2.jokeapi.dev/joke/Programming?safe-mode&type=single", request.RequestUri?.AbsoluteUri);
            return JsonResponse("""{"error":false,"type":"single","joke":"A test joke.","category":"Programming"}""");
        });
        using var http = new HttpClient(handler) { BaseAddress = new Uri("https://v2.jokeapi.dev/") };
        using var cache = new MemoryCache(new MemoryCacheOptions());
        var client = new JokeClient(http, cache);
        JokeDto first = await client.GetAsync(CancellationToken.None).ConfigureAwait(false);
        JokeDto second = await client.GetAsync(CancellationToken.None).ConfigureAwait(false);
        Assert.AreEqual(first, second);
        Assert.AreEqual(1, calls);
    }

    [TestMethod]
    [DataRow("""{"error":true}""")]
    [DataRow("""{"error":false,"type":"twopart","category":"Programming"}""")]
    [DataRow("""{"error":false,"type":"single","joke":"Test","category":"Misc"}""")]
    [DataRow("invalid JSON")]
    public async Task JokeClient_RejectsInvalidResponsesWithoutCaching(string payload)
    {
        int calls = 0;
        using var handler = new Handler(_ => { calls++; return JsonResponse(payload); });
        using var http = new HttpClient(handler) { BaseAddress = new Uri("https://v2.jokeapi.dev/") };
        using var cache = new MemoryCache(new MemoryCacheOptions());
        var client = new JokeClient(http, cache);
        await Assert.ThrowsAsync<JsonException>(() => client.GetAsync(CancellationToken.None)).ConfigureAwait(false);
        await Assert.ThrowsAsync<JsonException>(() => client.GetAsync(CancellationToken.None)).ConfigureAwait(false);
        Assert.AreEqual(2, calls);
    }

    [TestMethod]
    public async Task ApiPage_CannotSendRequestsToOtherServers()
    {
        await using var factory = CreateFactory(new StubClient(_ => Task.FromResult(new JokeDto("A test joke.", "Programming"))));
        using HttpClient client = factory.CreateClient();
        using HttpResponseMessage page = await client.GetAsync("/api-test-spark/").ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.OK, page.StatusCode);
        using HttpResponseMessage call = await client.GetAsync("/api-test-spark/remote-call?path=/").ConfigureAwait(false);
        Assert.AreEqual(HttpStatusCode.Forbidden, call.StatusCode);
        using JsonDocument? config = await client.GetFromJsonAsync<JsonDocument>("/api-test-spark/config").ConfigureAwait(false);
        Assert.IsNotNull(config);
        Assert.AreEqual(0, config.RootElement.GetProperty("remoteApiProfiles").GetArrayLength());
    }

    private static HttpResponseMessage JsonResponse(string payload) =>
        new(HttpStatusCode.OK) { Content = new StringContent(payload, Encoding.UTF8, "application/json") };
}
