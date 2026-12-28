using System.Text.Encodings.Web;
using System.Text.Json;

namespace UISampleSpark.UI.Themes;

/// <summary>Serves the React app with the visitor's theme already linked, so the page never flashes.</summary>
public static class SpkThemeDocument
{
    private const string Placeholder = "<!--spk-theme-->";

    /// <summary>Writes the built document with the theme link and the list of themes for the picker.</summary>
    /// <param name="context">The current request.</param>
    /// <param name="environment">Finds the built document.</param>
    /// <param name="catalog">The themes on offer.</param>
    /// <returns>The document, or 404 when the client has not been built.</returns>
    public static async Task<IResult> ServeAsync(HttpContext context, IWebHostEnvironment environment, SpkThemeCatalog catalog)
    {
        ArgumentNullException.ThrowIfNull(context);
        ArgumentNullException.ThrowIfNull(environment);
        ArgumentNullException.ThrowIfNull(catalog);

        var file = environment.WebRootFileProvider.GetFileInfo("react/directory/index.html");
        if (!file.Exists)
        {
            return Results.NotFound();
        }

        using var reader = new StreamReader(file.CreateReadStream());
        string html = await reader.ReadToEndAsync(context.RequestAborted).ConfigureAwait(false);
        SpkTheme current = catalog.Select(context.Request);
        string head = $"""
            <link id="spk-theme" rel="stylesheet" data-theme="{current.Id}" href="{HtmlEncoder.Default.Encode(current.Href)}" />
              <script id="spk-themes" type="application/json">{JsonSerializer.Serialize(catalog.Themes, JsonSerializerOptions.Web)}</script>
            """;

        context.Response.Headers.CacheControl = "no-cache";
        context.Response.Headers.Vary = "Cookie";
        return Results.Content(html.Replace(Placeholder, head, StringComparison.Ordinal), "text/html; charset=utf-8");
    }
}
