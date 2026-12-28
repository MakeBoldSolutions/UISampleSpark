using Microsoft.AspNetCore.Mvc.RazorPages;
using UISampleSpark.UI.Themes;

namespace UISampleSpark.UI.Pages.Garden.Themes;

/// <summary>Every theme on offer.</summary>
/// <param name="catalog">The themes on offer.</param>
public class IndexModel(SpkThemeCatalog catalog) : PageModel
{
    /// <summary>The themes, in the order of the theme picker.</summary>
    public IReadOnlyList<SpkTheme> Themes { get; } = catalog.Themes;
}
