using Microsoft.AspNetCore.Mvc.RazorPages;
using UISampleSpark.Core.Interfaces;
using UISampleSpark.Core.Models;

namespace UISampleSpark.UI.Pages.Garden.Departments;

/// <summary>One department and its employees.</summary>
/// <param name="service">Reads departments.</param>
public class DetailsModel(IEmployeeService service) : PageModel
{
    /// <summary>The department, or null when it does not exist.</summary>
    public DepartmentDto? Department { get; private set; }

    /// <summary>The department's employees, sorted by name.</summary>
    public IReadOnlyList<EmployeeDto> Employees { get; private set; } = [];

    /// <summary>Shows the department, or a 404 page.</summary>
    /// <param name="id">The department's id.</param>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    public async Task OnGetAsync(int id, CancellationToken token)
    {
        Department = await service.FindDepartmentByIdAsync(id, token);
        if (Department is null)
        {
            Response.StatusCode = StatusCodes.Status404NotFound;
            return;
        }

        Employees = [.. (Department.Employees ?? []).OrderBy(item => item.Name, StringComparer.OrdinalIgnoreCase)];
    }
}
