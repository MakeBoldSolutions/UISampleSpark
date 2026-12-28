using Microsoft.AspNetCore.Mvc.RazorPages;

namespace UISampleSpark.UI.Pages.Garden;

/// <summary>The garden's front door. It leads to the employee list until the dashboard is added.</summary>
public class IndexModel : PageModel
{
    /// <summary>Sends the visitor to the employee list and keeps a requested theme.</summary>
    /// <param name="theme">The theme from the link, if any. The next page checks it.</param>
    public IActionResult OnGet(string? theme) => RedirectToPage("/Garden/Employees/Index", new { theme });
}
