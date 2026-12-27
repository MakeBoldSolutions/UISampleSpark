using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.Extensions.Caching.Memory;

namespace UISampleSpark.UI.Integrations;

/// <summary>Wraps JokeAPI with a fixed destination, bounded response, and server-side cache.</summary>
public sealed class JokeClient(HttpClient httpClient, IMemoryCache cache) : IJokeClient
{
    private const string CacheKey = "uisamplespark:integrations:joke:v1";

    /// <inheritdoc />
    public async Task<JokeDto> GetAsync(CancellationToken cancellationToken)
    {
        if (cache.TryGetValue(CacheKey, out JokeDto? cached) && cached is not null)
            return cached;

        // GetAsync buffers at most HttpClient.MaxResponseContentBufferSize before parsing.
        using HttpResponseMessage response = await httpClient.GetAsync(
            "joke/Programming?safe-mode&type=single", cancellationToken).ConfigureAwait(false);
        response.EnsureSuccessStatusCode();
        UpstreamJoke? payload = await response.Content.ReadFromJsonAsync(
            IntegrationJsonContext.Default.UpstreamJoke, cancellationToken).ConfigureAwait(false);

        if (payload is null || payload.Error || payload.Type != "single"
            || string.IsNullOrWhiteSpace(payload.Joke) || payload.Joke.Length > 2000
            || payload.Category != "Programming")
            throw new JsonException("Unexpected joke response.");

        var result = new JokeDto(payload.Joke, payload.Category);
        cache.Set(CacheKey, result, TimeSpan.FromMinutes(5));
        return result;
    }

}

internal sealed record UpstreamJoke(
    [property: JsonPropertyName("error")] bool Error,
    [property: JsonPropertyName("type")] string? Type,
    [property: JsonPropertyName("joke")] string? Joke,
    [property: JsonPropertyName("category")] string? Category);

[JsonSerializable(typeof(UpstreamJoke))]
internal partial class IntegrationJsonContext : JsonSerializerContext;
