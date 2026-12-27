namespace UISampleSpark.UI.Integrations;

/// <summary>Reads a normalized programming joke through the server-owned integration.</summary>
public interface IJokeClient
{
    /// <summary>Returns a safe-mode joke, using the server cache when available.</summary>
    Task<JokeDto> GetAsync(CancellationToken cancellationToken);
}

/// <summary>The public integration contract; upstream details stay on the server.</summary>
public sealed record JokeDto(string Text, string Category);
