using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Mvc.ViewFeatures;
using WebSpark.Bootswatch.Services;

namespace UISampleSpark.UI.Themes;

/// <summary>A stylesheet that styles the shared <c>spk-</c> markup.</summary>
/// <param name="Id">The name used in the cookie and in <c>?theme=</c>.</param>
/// <param name="Name">The name shown to visitors.</param>
/// <param name="Framework">The CSS framework that built the theme.</param>
/// <param name="Href">The stylesheet URL.</param>
/// <param name="Intent">What the theme sets out to show.</param>
/// <param name="SourceUrl">Where visitors can read the theme's source.</param>
public sealed record SpkTheme(string Id, string Name, string Framework, string Href,
    [property: JsonIgnore] string Intent, [property: JsonIgnore] string SourceUrl)
{
    /// <summary>The <see cref="Framework"/> of themes built with Bootstrap.</summary>
    public const string Bootstrap = "Bootstrap";

    /// <summary>The <see cref="Framework"/> of themes built with Tailwind CSS.</summary>
    public const string Tailwind = "Tailwind CSS";
}

/// <summary>
/// The themes on offer. Bootstrap themes come from the WebSpark.Bootswatch package and Tailwind themes from
/// <c>client/themes</c>. Offer only themes that pass the contrast checks in the browser tests.
/// </summary>
public sealed class SpkThemeCatalog
{
    /// <summary>The cookie that stores a visitor's theme.</summary>
    public const string CookieName = "spk-theme";

    /// <summary>The default theme, and where the old Bootstrap demo address leads.</summary>
    public const string BootstrapDefault = "make-bold";

    /// <summary>Where the old Tailwind demo address leads.</summary>
    public const string TailwindDefault = "make-bold-tailwind";

    /// <summary>Builds the list once.</summary>
    /// <param name="packaged">The package's themes.</param>
    /// <param name="versions">Adds a content hash to this site's stylesheet URLs, so browsers fetch changed files.</param>
    /// <exception cref="InvalidOperationException">The package has no <c>spk-</c> stylesheet for a theme.</exception>
    public SpkThemeCatalog(StyleCache packaged, IFileVersionProvider versions)
    {
        ArgumentNullException.ThrowIfNull(packaged);
        ArgumentNullException.ThrowIfNull(versions);

        SpkTheme Bootstrap(string id, string name, string source)
        {
            var style = packaged.GetStyle(name);
            return new(id, name, SpkTheme.Bootstrap, style.spkCss
                ?? throw new InvalidOperationException($"WebSpark.Bootswatch has no spk- stylesheet for {name}."),
                $"{style.description}.", source);
        }

        SpkTheme Bootswatch(string id, string name) =>
            Bootstrap(id, name, $"https://github.com/thomaspark/bootswatch/tree/v5/dist/{id}");
        SpkTheme Tailwind(string id, string name, string intent) => new(id, name, SpkTheme.Tailwind,
            versions.AddFileVersionToPath(PathString.Empty, $"/react/themes/{id}.css"), intent,
            $"https://github.com/MakeBoldSolutions/UISampleSpark/tree/main/client/themes/{id}");

        Themes =
        [
            Bootstrap(BootstrapDefault, "Make Bold", "https://github.com/MakeBoldSolutions/NuGet/tree/main/eng/themes/custom/make-bold"),
            Bootswatch("brite", "Brite"),
            Bootswatch("sketchy", "Sketchy"),
            Tailwind(TailwindDefault, "Make Bold (cards)",
                "The Make Bold brand with a card layout. It shows that a stylesheet alone can turn a table into cards."),
            Tailwind("blueprint", "Blueprint",
                "A dense drafting-sheet layout. It shows that a stylesheet alone can move the header into a sidebar."),
            Tailwind("gazette", "Gazette",
                "A printed newspaper. It shows that a stylesheet alone can turn table rows into entries set in two columns."),
        ];
    }

    /// <summary>Every theme on offer. The first is the default.</summary>
    public IReadOnlyList<SpkTheme> Themes { get; }

    /// <summary>
    /// Picks the theme for a request: <c>?theme=</c>, then the cookie, then the default. A theme from
    /// <c>?theme=</c> is saved in the cookie, so the choice also works without JavaScript. Names that are not
    /// in <see cref="Themes"/> are ignored, so request text never reaches a path or the cookie.
    /// </summary>
    /// <param name="context">The current request.</param>
    /// <returns>A theme from <see cref="Themes"/>.</returns>
    public SpkTheme Select(HttpContext context)
    {
        ArgumentNullException.ThrowIfNull(context);
        if (Find(context.Request.Query["theme"]) is { } requested)
        {
            // Scripts write this cookie too, so it cannot be HttpOnly. It holds only a theme name.
            context.Response.Cookies.Append(CookieName, requested.Id, new CookieOptions
            {
                MaxAge = TimeSpan.FromDays(365),
                SameSite = SameSiteMode.Lax,
                Secure = context.Request.IsHttps,
                IsEssential = true
            });
            return requested;
        }

        return Find(context.Request.Cookies[CookieName]) ?? Themes[0];
    }

    /// <summary>Finds a theme by id, ignoring case.</summary>
    /// <param name="id">The id, usually from a request.</param>
    /// <returns>The theme, or null when it is not on offer.</returns>
    public SpkTheme? Find(string? id) =>
        Themes.FirstOrDefault(theme => string.Equals(theme.Id, id, StringComparison.OrdinalIgnoreCase));
}
