using Microsoft.AspNetCore.Mvc.RazorPages;
using UISampleSpark.Core.Interfaces;
using UISampleSpark.Core.Models;

namespace UISampleSpark.UI.Pages.Garden.Departments;

/// <summary>Every department.</summary>
/// <param name="service">Reads departments.</param>
public class IndexModel(IEmployeeService service) : PageModel
{
    /// <summary>The departments with their employees, sorted by name.</summary>
    public IReadOnlyList<DepartmentDto> Departments { get; private set; } = [];

    /// <summary>Loads the departments.</summary>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    public async Task OnGetAsync(CancellationToken token) =>
        Departments = [.. (await service.GetDepartmentsAsync(true, token)).OrderBy(item => item.Name, StringComparer.OrdinalIgnoreCase)];
}
