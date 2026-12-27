namespace UISampleSpark.UI.Themes;

/// <summary>A stylesheet that styles the shared <c>spk-</c> markup.</summary>
/// <param name="Id">The name used in the cookie and in <c>?theme=</c>.</param>
/// <param name="Name">The name shown to visitors.</param>
/// <param name="Framework">The CSS framework that built the theme.</param>
/// <param name="Href">The stylesheet URL.</param>
public sealed record SpkTheme(string Id, string Name, string Framework, string Href)
{
    /// <summary>The cookie that stores a visitor's theme.</summary>
    public const string CookieName = "spk-theme";

    /// <summary>Every theme on offer. The first is the default.</summary>
    public static IReadOnlyList<SpkTheme> All { get; } =
    [
        new("make-bold-bootstrap", "Make Bold (Bootstrap)", "Bootstrap", "/react/themes/make-bold-bootstrap.css"),
        new("sketchy", "Sketchy", "Bootstrap", "/react/themes/sketchy.css"),
        new("make-bold-tailwind", "Make Bold (Tailwind)", "Tailwind", "/react/themes/make-bold-tailwind.css"),
    ];

    /// <summary>
    /// Picks the theme for a request: <c>?theme=</c>, then the cookie, then the default. Names that are not
    /// in <see cref="All"/> are ignored, so request text never reaches a path.
    /// </summary>
    /// <param name="request">The current request.</param>
    /// <returns>A theme from <see cref="All"/>.</returns>
    public static SpkTheme Select(HttpRequest request)
    {
        ArgumentNullException.ThrowIfNull(request);
        return Find(request.Query["theme"]) ?? Find(request.Cookies[CookieName]) ?? All[0];
    }

    private static SpkTheme? Find(string? id) =>
        All.FirstOrDefault(theme => string.Equals(theme.Id, id, StringComparison.OrdinalIgnoreCase));
}
