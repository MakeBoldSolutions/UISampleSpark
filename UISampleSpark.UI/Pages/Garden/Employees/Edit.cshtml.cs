using UISampleSpark.Core.Interfaces;
using UISampleSpark.Core.Models;

namespace UISampleSpark.UI.Pages.Garden.Employees;

/// <summary>Changes an employee.</summary>
/// <param name="service">Reads and saves employees.</param>
public class EditModel(IEmployeeService service) : EmployeeFormPageModel(service)
{
    /// <summary>Shows the form with the saved values.</summary>
    /// <param name="id">The employee's id.</param>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    public async Task OnGetAsync(int id, CancellationToken token)
    {
        if (await LoadAsync(id, token))
        {
            Form = EmployeeForm.From(Employee!);
            await LoadDepartmentsAsync(token);
        }
    }

    /// <summary>Saves a valid form, then shows the employee.</summary>
    /// <param name="id">The employee's id.</param>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    /// <returns>A redirect, the form with its errors, or a 404 page.</returns>
    public async Task<IActionResult> OnPostAsync(int id, CancellationToken token)
    {
        // The service adds a new employee when the id is missing, so check that it still exists.
        if (!await LoadAsync(id, token))
        {
            return Page();
        }

        await LoadDepartmentsAsync(token);
        if (!IsFormValid())
        {
            return Page();
        }

        EmployeeResponse saved = await Service.UpdateAsync(id, Form.ApplyTo(Employee!), token);
        if (!saved.Success)
        {
            ModelState.AddModelError(string.Empty, saved.Message);
            return Page();
        }

        Notice = "Employee updated.";
        return RedirectToPage("Details", new { id });
    }
}
